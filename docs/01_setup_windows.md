# Установка на Windows (этап 3)

Все команды вводятся в **PowerShell**: меню «Пуск» → наберите `PowerShell` → Enter. Выполняйте по порядку и после каждого шага смотрите, что результат совпадает с ожидаемым. Если что-то пошло не так, пришлите мне текст ошибки целиком.

## Шаг 0. Скопируйте проект
Скопируйте папку `rpd-chatbot` на ваш компьютер, например в `C:\Projects\rpd-chatbot`, и перейдите в неё:

```powershell
cd C:\Projects\rpd-chatbot
```

## Шаг 1. Проверка Python, pip, Git
```powershell
python --version
pip --version
git --version
```
Ожидается Python 3.10 или новее. Если команда не найдена, установите Python с python.org и при установке поставьте галочку «Add python.exe to PATH». Git нужен только для хранения версий проекта; без него всё будет работать.

## Шаг 2. Виртуальное окружение
Окружение — отдельная папка с библиотеками только для этого проекта.
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```
В начале строки должно появиться `(.venv)`. Если PowerShell пишет, что выполнение скриптов запрещено, выполните один раз `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, ответьте `Y` и повторите активацию.

## Шаг 3. Установка библиотек
```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```
Проверка:
```powershell
pip show litellm chromadb
```

## Шаг 4. Тесты чанкинга (проверка проекта)
```powershell
python -m pytest -q tests
```
Ожидается, что все тесты пройдут.

## Шаг 5. Ключ Groq (бесплатно)
1. Откройте https://console.groq.com/keys и войдите (можно через Google-аккаунт).
2. Нажмите «Create API Key» и скопируйте ключ.
3. Создайте файл `.env` из шаблона и откройте его в Блокноте:
```powershell
copy .env.example .env
notepad .env
```
4. Замените `вставьте_ваш_ключ_сюда` на ваш ключ и сохраните файл. Ключ нельзя публиковать и добавлять в Git (`.env` уже в `.gitignore`).

Бесплатный тариф ограничивает число токенов в минуту. Текст вопроса и найденные фрагменты руководства передаются в облако Groq; для внутренних документов это решение нужно согласовать.

## Шаг 6. Ollama для эмбеддингов
1. Скачайте и установите Ollama с https://ollama.com/download/windows.
2. Загрузите модель эмбеддингов (около 1,2 ГБ):
```powershell
ollama pull bge-m3
```
3. Проверьте список моделей: `ollama list`.

## Шаг 7. Проверка подключения
```powershell
python scripts\check_llm.py
```
Ожидаемый результат: ответ модели и «Получен вектор длиной 1024», затем «Итог: всё работает».

Типичные ошибки:
- `AuthenticationError` / `API key not valid`: неверный или не сохранён ключ в `.env`.
- `model_not_found` / `NotFoundError`: модель недоступна для вашего ключа. Список доступных моделей: https://console.groq.com/docs/models ; поправьте `model:` в `config/litellm_config.yaml`.
- `Connection refused` на эмбеддингах: Ollama не запущен. Запустите приложение Ollama и повторите.
- `RateLimitError`: превышен лимит бесплатного тарифа; бот сам ждёт и повторяет запрос, при частых случаях подождите минуту.

## Как сменить модель
Откройте `config/litellm_config.yaml` и измените строку `model:` у `chat-model` (например, на `groq/openai/gpt-oss-20b` или на `ollama_chat/qwen2.5:3b` вместе с `api_base`, чтобы работать полностью локально). Код менять не нужно.
