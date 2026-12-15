# Вольт · Чат поддержки покупателей

Учебное веб-приложение для интернет-магазина электроники. Бот отвечает на вопросы о заказах, доставке, оплате, возвратах и гарантии. Реальные заказы и платёжные операции магазина к проекту не подключены.

Для backend используются FastAPI, асинхронный SQLAlchemy, SQLite и Alembic. Интерфейс написан на HTML5, CSS3 и JavaScript и обслуживается тем же сервером. Ввод и отправка работают и на компьютере, и на телефоне. Интерфейс хранит токен и выбранный диалог в `localStorage`, а переписка сохраняется в базе данных.

## Установка и запуск

Понадобится Python 3.12 или новее. Распакуйте архив и откройте терминал в папке `volt-support`.

### Windows · PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -c "from pathlib import Path; from secrets import token_hex; Path('.env').open('x', encoding='utf-8').write('JWT_SECRET=' + token_hex(32) + chr(10))"
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --reload
```

### macOS и Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -c "from pathlib import Path; from secrets import token_hex; Path('.env').open('x', encoding='utf-8').write('JWT_SECRET=' + token_hex(32) + chr(10))"
python -m alembic upgrade head
python -m uvicorn app.main:create_app --factory --reload
```

Команду создания `.env` выполните один раз. Alembic создаст файл `volt.db` и применит миграцию. При следующем запуске используйте команду Uvicorn. Если появились новые миграции, перед запуском снова выполните `alembic upgrade head`.

- [Веб-интерфейс](http://127.0.0.1:8000/)
- [Swagger UI](http://127.0.0.1:8000/docs)
- [OpenAPI JSON](http://127.0.0.1:8000/openapi.json)

## Как проверить работу в браузере

1. Нажмите «Войти» → «Создать аккаунт». Придумайте логин длиной 3–32 символа и пароль длиной от 8 символов.
2. Нажмите «Новый чат», выберите «Где мой заказ?» или напишите свой вопрос. Сообщение отправляется кнопкой или клавишей Enter. Shift + Enter добавляет новую строку.
3. Во время ожидания показывается «Бот печатает». Следующее сообщение можно отправить после появления ответа.
4. Обновите страницу и откройте диалог в списке. Обе реплики должны сохраниться.
5. Нажмите «Очистить чат» и подтвердите действие. История этого диалога удалится из базы.

## API

Запросы с данными принимают JSON. Для защищённых маршрутов добавьте заголовок `Authorization: Bearer <access_token>`.

| Метод и путь | Доступ | Что делает |
| --- | --- | --- |
| `POST /auth/register` | Открытый | Создаёт аккаунт и выдаёт JWT. |
| `POST /auth/login` | Открытый | Проверяет логин и пароль, выдаёт JWT. |
| `POST /chat/session` | По JWT | Создаёт диалог и возвращает его UUID. |
| `GET /chat/sessions` | По JWT | Возвращает диалоги текущего пользователя. |
| `POST /chat/message` | Владелец диалога | Сохраняет пользовательскую реплику и ответ бота одной транзакцией, возвращает обе записи. |
| `GET /chat/history/{session_id}` | Владелец диалога | Возвращает сообщения по порядку отправки. |
| `DELETE /chat/history/{session_id}` | Владелец диалога | Удаляет сообщения в диалоге, оставляя сам диалог доступным. |

Неверные данные дают `422`, занятый логин — `409`, отсутствие действующей авторизации — `401`. Для чужого или отсутствующего диалога API возвращает `404`.

### Примеры запросов

Команды ниже записаны для Bash. В Swagger UI можно выполнить те же запросы. После регистрации или входа нажмите **Authorize** и вставьте значение `access_token` без префикса `Bearer`.

```bash
curl -X POST http://127.0.0.1:8000/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"username":"demo_buyer","password":"example-pass-42"}'

curl -X POST http://127.0.0.1:8000/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"demo_buyer","password":"example-pass-42"}'
```

Скопируйте токен из ответа и создайте диалог.

```bash
VOLT_TOKEN='вставьте access_token'
curl -X POST http://127.0.0.1:8000/chat/session \
  -H "Authorization: Bearer $VOLT_TOKEN"
```

Скопируйте поле `id` из ответа. Отправьте сообщение и запросите историю.

```bash
VOLT_SESSION='вставьте id диалога'
curl -X POST http://127.0.0.1:8000/chat/message \
  -H "Authorization: Bearer $VOLT_TOKEN" \
  -H 'Content-Type: application/json' \
  -d "{\"session_id\":\"$VOLT_SESSION\",\"text\":\"Где мой заказ?\"}"

curl "http://127.0.0.1:8000/chat/history/$VOLT_SESSION" \
  -H "Authorization: Bearer $VOLT_TOKEN"
```

## Тесты

В новом терминале из папки проекта запустите одну из команд после установки зависимостей.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

```bash
.venv/bin/python -m pytest -q
```

Пять тестов проверяют сессию, запись обеих реплик, историю, очистку, изоляцию пользователей, валидацию, регистрацию и авторизацию. Фикстуры создают отдельную временную SQLite-базу для каждого теста и применяют миграцию Alembic.

## Устройство проекта

| Раздел | Содержание |
| --- | --- |
| `app/routers/` | Асинхронные эндпоинты аккаунта и диалогов |
| `app/models.py`, `app/database.py` | Модели пользователя, диалога и сообщения, подключение к базе |
| `app/schemas.py` | Pydantic-схемы запросов и ответов |
| `app/security.py` | Хеширование паролей Argon2id, JWT и проверка пользователя |
| `app/bot.py` | Шаблоны для выбора ответа и запасной ответ |
| `app/main.py` | Настройки FastAPI, обработчики ошибок и журнал запросов |
| `frontend/` | Страница, стили, сценарии и локальные визуальные ресурсы |
| `migrations/`, `tests/` | Миграции базы и автоматические тесты |

Токен по умолчанию действует 60 минут. В журналах записываются метод, маршрут, код ответа и длительность запроса. Ошибки сервера записываются с трассировкой.

## Ресурсы

- [Пример FastAPI с JWT и Argon2](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/)
- [Документация Alembic по асинхронным миграциям](https://alembic.sqlalchemy.org/en/latest/cookbook.html#using-asyncio-with-alembic)
- Swagger UI работает с локальными файлами. Лицензия Apache 2.0 находится в `frontend/vendor/swagger/LICENSE`. [Документация FastAPI](https://fastapi.tiangolo.com/how-to/custom-docs-ui-assets/)
- Manrope используется по SIL Open Font License. Текст лицензии лежит в `frontend/assets/manrope-OFL.txt`.
- Для баннера использована сгенерированная иллюстрация наушников `frontend/assets/headphones.webp`. Запрос описывал зелёные наушники на тёмно-зелёном студийном фоне, свободное место слева и отсутствие текста и логотипов.
- Генерация была запрошена у GPT
