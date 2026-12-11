# DevOps: Git, GitHub, автотесты, Docker

Что делает каждая часть:

| Часть | Зачем |
|---|---|
| **Git** | хранит историю изменений кода: что и когда менялось, можно откатиться |
| **GitHub (закрытый репозиторий)** | копия кода в интернете, к которой можно дать доступ научному руководителю |
| **GitHub Actions** | при каждой загрузке кода сам запускает тесты и проверяет сборку Docker; зелёная галочка = всё хорошо |
| **Docker / docker compose** | запускает бота, Ollama и всё нужное одной командой на любом компьютере, без установки Python и библиотек |

**Что НЕ попадает в Git (так задумано, см. `.gitignore`):** `.env` (ваш ключ), папка `knowledge_base/` (внутренние руководства), `source/` (исходный DOCX), `vector_db/` (индекс), `.venv/`, `reports/`, `*.zip`. В репозитории только код.

Все команды выполняются в PowerShell в папке проекта (откройте папку в проводнике, в адресной строке напишите `powershell`, Enter).

---

## Часть 1. Git и GitHub

### 1.1. Установите Git
```powershell
git --version
```
Если «команда не найдена»: скачайте и установите Git с https://git-scm.com/download/win (все вопросы установщика можно оставить по умолчанию), закройте PowerShell и откройте заново.

### 1.2. Представьтесь Git (один раз на компьютере)
```powershell
git config --global user.name "Ваше Имя"
git config --global user.email "ваша_почта@example.com"
```

### 1.3. Создайте репозиторий в папке проекта
```powershell
git init
git branch -M main
```

### 1.4. ОБЯЗАТЕЛЬНАЯ проверка: ничего секретного не попадёт в Git
```powershell
git check-ignore -v .env knowledge_base\01_general_information.md source\RPD_teacher_guide.docx vector_db
```
Для каждого файла должна быть выведена строка с правилом из `.gitignore`. Если какой-то файл не выведен, он не защищён: остановитесь и напишите мне.

Затем:
```powershell
git add .
git status
```
В списке «Changes to be committed» должны быть только код и документация: `src/`, `config/`, `scripts/`, `tests/`, `docs/`, `tools/`, `README.md`, `Dockerfile`, `docker-compose.yml`, `.github/` и т. п. Не должно быть: `.env`, `.venv`, `knowledge_base/01_…`, `source/`, `vector_db/`, `*.zip`. Допустим только `knowledge_base/README.md`.

Если что-то лишнее всё же попало:
```powershell
git rm -r --cached путь_к_лишнему
```

### 1.5. Первый коммит (снимок состояния)
```powershell
git commit -m "Первая версия RAG-бота по системе РПД"
```

### 1.6. Создайте ЗАКРЫТЫЙ репозиторий на GitHub
1. Зарегистрируйтесь или войдите на https://github.com.
2. Нажмите «+» → «New repository».
3. Имя, например, `rpd-chatbot`. Выберите **Private** (закрытый). Не ставьте галочки «Add README», «.gitignore», «license».
4. Нажмите «Create repository». Скопируйте адрес вида `https://github.com/ВАШ_ЛОГИН/rpd-chatbot.git`.

### 1.7. Отправьте код на GitHub
```powershell
git remote add origin https://github.com/ВАШ_ЛОГИН/rpd-chatbot.git
git push -u origin main
```
Откроется окно входа в GitHub, войдите. После этого обновите страницу репозитория: файлы должны появиться.

Позже, после изменений: `git add .` → `git commit -m "что изменили"` → `git push`.

Чтобы дать доступ руководителю: репозиторий → Settings → Collaborators → Add people (понадобится его логин GitHub).

### 1.8. Автотесты (GitHub Actions)
Ничего настраивать не нужно: файл `.github/workflows/tests.yml` уже в проекте. После `git push` откройте репозиторий → вкладка **Actions**. Должен появиться запуск «tests» с двумя задачами: `pytest` и `docker`. Зелёная галочка означает успех. В CI нет внутренних руководств, поэтому тесты, которым нужна настоящая база знаний, пропускаются (это нормально): проверяются остальные тесты и сборка образа.

---

## Часть 2. Docker

### 2.1. Установите Docker Desktop
1. Скачайте с https://www.docker.com/products/docker-desktop/ и установите (при вопросе оставьте включённым WSL 2). Может потребоваться перезагрузка.
2. Запустите Docker Desktop и дождитесь, пока в нём появится зелёный статус «Engine running».
3. Проверка:
```powershell
docker --version
docker compose version
```

### 2.2. Подготовьте файлы
В папке проекта должны быть:
- `.env` с вашим `GROQ_API_KEY` (строка `OLLAMA_API_BASE` в Docker подменяется автоматически, её трогать не надо);
- папка `knowledge_base\` с файлами руководств (они у вас уже есть).

### 2.3. Запустите всё одной командой
Закройте обычный запуск (`start_web.bat`), если он работает: он занимает тот же порт 8000. Затем:
```powershell
docker compose up --build
```
Что произойдёт при **первом** запуске (это долго, 10–30 минут, зависит от интернета):
1. скачается образ Ollama и соберётся образ бота;
2. `ollama-pull` скачает модель `bge-m3` (около 1,2 ГБ);
3. бот дождётся Ollama, проиндексирует базу знаний (будет строка «Готово: 100 фрагментов») и запустит сайт.

Когда увидите «Чат-бот запущен», откройте в браузере `http://127.0.0.1:8000`.

Повторные запуски быстрые: модель и индекс сохраняются в томах Docker. Если вы изменили файлы в `knowledge_base\`, индекс пересоберётся сам при следующем запуске.

### 2.4. Остановка и управление
- Остановить: `Ctrl+C` в окне, где запущено, затем `docker compose down`.
- Запустить в фоне: `docker compose up -d`; смотреть журнал: `docker compose logs -f bot`.
- Полностью стереть данные (индекс и скачанную модель): `docker compose down -v`.

### 2.5. Если что-то не работает
| Симптом | Причина и решение |
|---|---|
| `error during connect` / `Cannot connect to the Docker daemon` | Docker Desktop не запущен: запустите и дождитесь «Engine running» |
| `port is already allocated` (порт 8000) | работает `start_web.bat` или другое окно с ботом: закройте его |
| `В папке knowledge_base нет файлов .md` | положите руководства в `knowledge_base\` и повторите `docker compose up` |
| `Жду Ollama (…)` много раз подряд | модель ещё скачивается: подождите; смотрите `docker compose logs ollama-pull` |
| `AuthenticationError` в журнале | неверный ключ в `.env`; после правки выполните `docker compose up -d --force-recreate bot` |
| `env file .env not found` | создайте `.env` из `.env.example` (`copy .env.example .env`) |

---

## Что я проверял, а что нет
- Проверено у меня: тесты проходят; в репозиторий (пробная копия) не попадают `.env`, `knowledge_base`, `source`, `*.zip`; файл `docker-compose.yml` проходит проверку `docker compose config`; сайт запускается с `--host` и `--no-browser`; синтаксис workflow корректен.
- **Не проверено:** сборка образа и запуск контейнеров (в моей среде нет Docker-демона) и реальный запуск GitHub Actions. Первый запуск на вашем компьютере и есть эта проверка: если будет ошибка, пришлите вывод целиком.
