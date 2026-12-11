"""Оценка качества поиска (и, по желанию, ответов) на tests/eval_questions.json.

Примеры (из корня проекта):
  python scripts/run_eval.py                 # поиск по индексу ChromaDB (нужен Ollama)
  python scripts/run_eval.py --generate      # + ответы модели и автопроверка
  python scripts/run_eval.py --offline       # без Ollama: слабый лексический поиск (для проверки самих тестов)
Отчёт сохраняется в reports/.
"""
import argparse
import json
import time
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from chatbot import build_pipeline  # noqa: E402


def overlaps(meta, pages):
    return any(meta["page_start"] <= p <= meta["page_end"] for p in pages)


def is_hit(hit, q):
    if not q["expected_file"]:
        return False
    # сводный файл 12_* пересказывает факты оригинала и ссылается на его страницы, поэтому
    # попадание в него по нужной странице тоже считаем верным
    if hit.meta["file"] != q["expected_file"] and not hit.meta["file"].startswith(("12_", "dep_13")):
        return False
    return not q["expected_pages"] or overlaps(hit.meta, q["expected_pages"])


def _norm(t: str) -> str:
    """Приводит текст к виду для сравнения: регистр, неразрывные пробелы, тире."""
    t = t.lower().replace("\u00a0", " ").replace("\u202f", " ").replace("\u2011", "-")
    return t.replace("—", "-").replace("–", "-").replace("«", "").replace("»", "")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--generate", action="store_true")
    ap.add_argument("--role", default="teacher", help="teacher или department (по умолчанию teacher)")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    questions = json.loads((ROOT / "tests" / "eval_questions.json").read_text(encoding="utf-8"))
    dep_file = ROOT / "tests" / "eval_questions_department.json"
    if dep_file.exists():
        questions += json.loads(dep_file.read_text(encoding="utf-8"))
    from config import load_config

    roles = load_config().get("roles", {})
    if args.role not in roles:
        raise SystemExit(f"Неизвестная роль {args.role!r}. Доступны: {', '.join(roles)}")
    audiences = roles[args.role]
    pipe = build_pipeline(offline=args.offline).for_audiences(audiences)
    retr = pipe.retriever
    k = retr.top_k
    rows, rr, h1, h3, hk, n_in = [], 0.0, 0, 0, 0, 0
    scores_in, scores_out = [], []

    for q in questions:
        # вопрос по материалам, недоступным этой роли, должен остаться без ответа (как «нет в базе»)
        q_type = q["type"]
        if q.get("audience", "teacher") not in audiences:
            q = {**q, "type": "not_in_kb", "must_include": ["нет информации"]}
            q_type = "no_access"
        hits = retr.search(q["question"], audiences)  # без порога, чтобы видеть реальные значения
        top = hits[0].score if hits else 0.0
        row = {"id": q["id"], "question": q["question"], "type": q["type"], "no_access": q_type == "no_access", "top_score": round(top, 3)}
        if q["type"] == "in_kb":
            n_in += 1
            scores_in.append(top)
            rank = next((i for i, h in enumerate(hits, 1) if is_hit(h, q)), None)
            row["rank"] = rank
            if rank:
                rr += 1 / rank
                h1 += rank == 1
                h3 += rank <= 3
                hk += 1
        else:
            scores_out.append(top)
        if args.generate:
            pipe.reset()
            ans = pipe.answer(q["question"])
            print(f"  [{len(rows) + 1}/{len(questions)}] {q['question'][:60]}", flush=True)
            time.sleep(6)  # бесплатный лимит Groq: ~8000 токенов в минуту
            text = _norm(ans.text)
            found = [m for m in q["must_include"] if _norm(m) in text]
            row["answer"] = ans.render()
            row["used_llm"] = ans.used_llm
            row["must_found"] = f"{len(found)}/{len(q['must_include'])}"
            row["missing"] = [m for m in q["must_include"] if _norm(m) not in text]
        rows.append(row)

    leaked = [r["id"] for r in rows if r["no_access"] and r.get("answer") and not r["answer"].startswith(("В руководстве нет информации", "Я отвечаю"))]
    mode = "offline (лексический TF-IDF, НЕ нейросетевой поиск)" if args.offline else "ChromaDB + модель эмбеддингов из config"
    lines = [f"# Отчёт оценки RAG", f"", f"Дата: {datetime.now():%Y-%m-%d %H:%M}", f"Режим поиска: {mode}",
             f"Роль: {args.role} (доступные руководства: {audiences})", f"top_k = {k}, min_score = {retr.min_score}", "", "## Поиск (вопросы, ответ на которые есть в базе)", "",
             f"- Вопросов: {n_in}",
             f"- Hit@1: {h1}/{n_in}, Hit@3: {h3}/{n_in}, Hit@{k}: {hk}/{n_in}, MRR: {rr / n_in:.3f}",
             f"- Лучший score у вопросов из базы: min {min(scores_in):.3f}, медиана {sorted(scores_in)[len(scores_in)//2]:.3f}",
             f"- Лучший score у вопросов вне базы/вне темы: max {max(scores_out):.3f}" if scores_out else "",
             "- Для порога min_score ориентируйтесь на разрыв между этими значениями.", "",
             "## Промахи поиска (ожидаемый фрагмент не вошёл в top_k)", ""]
    for r in rows:
        if r["type"] == "in_kb" and not r.get("rank"):
            lines.append(f"- №{r['id']} «{r['question']}» (score {r['top_score']})")
    if args.generate:
        lines += ["", "## Генерация (автопроверка по ключевым словам; обязательно просмотрите ответы глазами)", ""]
        for r in rows:
            lines.append(f"### №{r['id']} {r['question']}\n\nКлючевые слова найдены: {r['must_found']}"
                         + (f", не найдены: {r['missing']}" if r["missing"] else "") + f"\n\n{r['answer']}\n")
    n_no = sum(r["no_access"] for r in rows)
    if n_no:
        lines += ["", f"## Проверка прав: вопросов по закрытым для роли материалам: {n_no}",
                  f"Ответы, в которых бот НЕ отказал (должно быть пусто): {leaked if args.generate else 'не проверялось (нужен --generate)'}"]
    out = ROOT / "reports"
    out.mkdir(exist_ok=True)
    name = f"eval_{'offline' if args.offline else 'online'}{'_gen' if args.generate else ''}_{args.role}"
    (out / f"{name}.md").write_text("\n".join(lines), encoding="utf-8")
    (out / f"{name}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n".join(lines[:16]))
    print(f"\nОтчёт: reports/{name}.md")


if __name__ == "__main__":
    main()
