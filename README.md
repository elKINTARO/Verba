# 📘 Verba

> *Кросплатформний месенджер із живим перекладом у чаті: кожен пише своєю мовою, а співрозмовник читає своєю. Підтримує вкладення та переклад файлів, які зберігаються у сховищі S3.*

---

## 👤 Автор

- **ПІБ**: Федотов Кирил Олександрович
- **Група**: ФеІ-36
- **Керівник**: Каськун О. Д., асистент
- **Дата виконання**: 10.12.2026

---

## 📌 Загальна інформація

- **Тип проєкту**: Кросплатформний застосунок (iOS, Android, веб) із серверною частиною
- **Мова програмування**: Python 3.12 (сервер), TypeScript (клієнт)
- **Фреймворки / Бібліотеки**:
  - сервер: FastAPI, Uvicorn, SQLAlchemy 2 (asyncpg), Alembic, Pydantic, redis-py, httpx, Lingua, pypdf, Pillow
  - клієнт: React Native 0.86, Expo SDK 57, Expo Router, TanStack Query, react-native-web
  - сховища: PostgreSQL 16, Redis 7, S3-сумісне сховище файлів (Cloudflare R2)
  - переклад: Gemini API або Claude API (за спільним інтерфейсом)
- **Тема курсової роботи**: Розробка кросплатформного месенджера з живим перекладом у чаті, підтримкою вкладень та перекладом файлів, які зберігаються у сховищі S3, на базі мови Python та React Native (Expo)

---

## 🧠 Опис функціоналу

- 🔐 Вхід за номером телефону з одноразовим кодом із SMS; вихід з усіх пристроїв; видалення облікового запису
- 💬 Особисті та групові чати в реальному часі (WebSocket): відповіді, редагування, видалення, реакції, позначки прочитання, індикатор набору, статус «у мережі»
- 🌐 Живий переклад кожного повідомлення мовою читача між 12 мовами; оригінал завжди видно під перекладом
- 🎚️ П’ять стилів перекладу (нейтральний, діловий, дружній, прямий, м’який) та врахування граматичного роду
- 👀 Попередній перегляд перекладу під час набору повідомлення
- 📎 Вкладення: зображення, документи, голосові повідомлення; файли зберігаються у сховищі S3 і видаються за підписаними посиланнями
- 📄 Переклад файлів DOCX, XLSX, PDF, TXT, CSV мовою читача зі збереженням структури документа
- 🎙️ Розшифрування голосових повідомлень у текст та його переклад
- 🔎 Контакти, пошук людей за номером, пошук у повідомленнях, блокування користувачів
- 🔔 Push-сповіщення на телефоні та сповіщення в браузері
- 🛠️ Панель адміністратора: облік витрат на переклад, розгляд скарг, керування доступом
- 📱 Один клієнтський код для iOS, Android і браузера; інтерфейс 12 мовами, світла й темна теми

---

## 🧱 Опис основних класів / файлів

| Клас / Файл | Призначення |
|-------------|-------------|
| `backend/app/main.py` | Точка входу сервера: створення застосунку FastAPI, план фонових задач, реєстрація маршрутів |
| `backend/app/core/config.py` | Налаштування зі змінних середовища та перевірка їх безпечності |
| `backend/app/api/routes/*.py` | REST-маршрути: `auth`, `users`, `chats`, `contacts`, `attachments`, `voice`, `admin` |
| `backend/app/api/ws/routes.py` | WebSocket: автентифікація з’єднання, диспетчер кадрів, надсилання повідомлень |
| `backend/app/models/*.py` | Моделі SQLAlchemy, по одній таблиці у файлі (18 таблиць) |
| `backend/app/services/chat.py` | Логіка чатів: створення, учасники, повідомлення, історія |
| `backend/app/services/queue.py` | Надійна черга завдань на Redis (переклад, документи, розшифрування) |
| `backend/app/services/presence.py` | Реєстр з’єднань, присутність, розсилання кадрів через Redis Pub/Sub |
| `backend/app/services/translation/service.py` | Переклад повідомлення: читачі, контекст, перевірка відповіді моделі |
| `backend/app/services/translation/prompts.py` | Побудова запитів до мовної моделі: стилі, рід, захист від ін’єкцій |
| `backend/app/services/translation/router.py` | Вибір дешевої або сильної моделі |
| `backend/app/services/translation/cache.py` | Кеш перекладів у Redis |
| `backend/app/services/translation/providers/` | Постачальники перекладу: Gemini, Claude, тестовий |
| `backend/app/services/attachments.py` | Приймання файлів, перевірка типу, запис у сховище, підписані посилання |
| `backend/app/services/storage/providers/r2.py`, `sigv4.py` | Клієнт S3-сумісного сховища та підпис запитів Signature V4 |
| `backend/app/services/documents/` | Розбирання та збирання DOCX, XLSX, PDF, TXT, CSV; обробник перекладу документів |
| `backend/alembic/versions/` | 39 міграцій схеми бази даних |
| `backend/tests/` | 2487 тестів сервера (pytest) |
| `backend/qa/` | Оцінювання якості перекладу мовними моделями |
| `mobile/app/` | Екрани застосунку (файлова маршрутизація Expo Router) |
| `mobile/app/chat/[chatId].tsx` | Екран розмови |
| `mobile/components/MessageBubble.tsx` | Бульбашка повідомлення з перекладом та оригіналом |
| `mobile/components/Composer.tsx` | Поле вводу з попереднім переглядом перекладу |
| `mobile/services/ws.ts` | WebSocket-з’єднання з повторним під’єднанням |
| `mobile/hooks/useChatSocket.ts` | Оновлення кешу даних за кадрами WebSocket |
| `mobile/locales/*.json` | Переклади інтерфейсу 12 мовами |
| `mobile/__tests__/` | 1821 тест клієнта (Jest) |
| `docker-compose.yml`, `Makefile` | Локальне середовище та команди для типових дій |
| `render.yaml` | Опис демонстраційного розгортання |

---

## ▶️ Як запустити проєкт "з нуля"

### 1. Встановлення інструментів

- Docker із Docker Compose (сервер, PostgreSQL, Redis)
- Node.js 20 або новіший + npm (клієнт і його тести)
- [uv](https://docs.astral.sh/uv/) (залежності Python для тестів сервера)
- для мобільного застосунку: симулятор iOS (Xcode) або емулятор Android

### 2. Клонування репозиторію

```bash
git clone https://github.com/elKINTARO/Verba.git
cd Verba
```

### 3. Встановлення залежностей

```bash
# Сервер: образ Docker збирається сам під час запуску.
# Для тестів сервера на власному комп'ютері:
make backend-install

# Клієнт
make mobile-install
```

### 4. Створення `.env` файлів

```bash
cp .env.example .env
```

#### Для сервера (файл `.env` у корені репозиторію):

```
ENVIRONMENT=development
POSTGRES_PASSWORD=<випадковий рядок>
APP_DB_PASSWORD=<випадковий рядок>
REDIS_PASSWORD=<випадковий рядок>
JWT_SECRET=<довгий випадковий рядок, наприклад: openssl rand -hex 32>

# mock - тестовий переклад без ключів; gemini або claude - справжній
TRANSLATION_PROVIDER=mock
GEMINI_API_KEY=

# console - код підтвердження друкується в журналі сервера (make logs)
SMS_PROVIDER=console

# Вкладення, голосові та переклад документів: memory (локально) або r2
STORAGE_PROVIDER=memory
```

#### Для клієнта (файл `mobile/.env`, зразок у `mobile/.env.example`):

```
EXPO_PUBLIC_API_URL=http://localhost:8000
```

### 5. Запуск

```bash
# Сервер, PostgreSQL і Redis
make up
make migrate        # обов'язково: міграції не застосовуються автоматично
make health         # {"status":"ok"}

# Вебверсія відкривається за адресою http://localhost:8000
# Документація API (у режимі розробки): http://localhost:8000/docs

# Мобільний клієнт
make mobile-start   # сервер розробки Expo
make mobile-ios     # симулятор iOS
make mobile-android # Android
```

### 6. Тести

```bash
make backend-test      # pytest
make mobile-test       # jest
make mobile-typecheck  # tsc --noEmit
```

---

## 🔌 API приклади

Усі REST-маршрути мають префікс `/api`. Після входу запити надсилаються із заголовком `Authorization: Bearer <access_token>`.

### 🔐 Авторизація

**POST /api/auth/phone/request-code**

```json
{
  "phone": "+380501234567",
  "language": "uk"
}
```

**POST /api/auth/phone/verify**

```json
{
  "phone": "+380501234567",
  "code": "123456"
}
```

**Response:**

```json
{
  "access_token": "jwt_token_here",
  "token_type": "bearer",
  "is_new_user": true,
  "user": { "id": "…", "display_name": "", "reading_language": "uk" }
}
```

**PATCH /api/users/me** — профіль і мова читання

```json
{
  "display_name": "Кирил",
  "reading_language": "uk",
  "understood_languages": ["en"]
}
```

---

### 💬 Чати та повідомлення

**POST /api/chats** — відкрити особистий чат

```json
{
  "user_id": "3f0c2a5e-…"
}
```

**GET /api/chats** — список чатів.

**GET /api/chats/{chat_id}/messages** — історія повідомлень (з перекладом мовою читача).

**POST /api/chats/{chat_id}/translation-preview** — попередній перегляд перекладу чернетки

```json
{
  "text": "Привіт, як справи?"
}
```

**Response:**

```json
{
  "target_lang": "en",
  "translated_text": "Hi, how are you?"
}
```

**PATCH /api/chats/{chat_id}/style** — стиль перекладу вихідних повідомлень

```json
{
  "style_preference": "business"
}
```

**WebSocket /api/ws** — надсилання повідомлення та отримання перекладу

```json
{ "type": "auth", "payload": { "token": "jwt_token_here" } }
{ "type": "message.send", "payload": { "chat_id": "…", "text": "Привіт!", "client_msg_id": "c1" } }
```

Сервер відповідає кадрами `message.ack` (відправникові), `message.new` (оригінал усім учасникам) і `message.translated` (переклад читачам певної мови).

---

### 📎 Вкладення та переклад файлів

**POST /api/attachments** — завантажити файл (тіло запиту — сам файл; тип у `Content-Type`, ім’я в заголовку `X-File-Name`). Відповідь містить `id`, який передається в кадрі `message.send` як `attachment_id`.

**GET /api/attachments/{id}** — перенаправлення (302) на короткочасне підписане посилання у сховищі S3.

**POST /api/attachments/{id}/translate** — замовити переклад документа мовою читача.

**GET /api/attachments/{id}/translated** — перекладений файл (перенаправлення на сховище).

---

## 🖱️ Інструкція для користувача

1. **Перший запуск** — екран вітання:
   - `Продовжити з номером телефону` — увести номер і шестизначний код із SMS
   - далі вказати ім’я, обрати мову читання та, за бажанням, стать (для правильних граматичних форм у перекладі)

2. **Список чатів**:
   - Кнопка `➕ Новий чат` — знайти людину за номером телефону й почати розмову або створити групу
   - Пошук угорі шукає в чатах і повідомленнях

3. **У чаті**:
   - Пишіть своєю мовою — співрозмовник побачить переклад, а під ним оригінал
   - Над полем вводу показано, що саме прочитає співрозмовник
   - Кнопка `Стиль` змінює тон перекладу ваших повідомлень
   - `📎` — надіслати фото, документ; `🎙️` — записати голосове повідомлення
   - Під документом: `Перекласти документ`; під голосовим: показати текст і переклад
   - Довге натискання на повідомленні: відповісти, реакція, редагувати, видалити, поскаржитися на переклад

4. **Налаштування**:
   - Увімкнути або вимкнути переклад у реальному часі
   - `Мови, які я розумію` — повідомлення цими мовами не перекладаються
   - Тема оформлення: світла, темна, авто
   - `🚪 Вийти`, `Вийти на всіх пристроях`, `Видалити акаунт`

---

## 📷 Приклади / скриншоти

Знімки екрана лежать у теці `/screenshots/`:

- `welcome.jpg`, `phone.jpg`, `code.jpg` — вітання та вхід
- `lang.jpg`, `gender.jpg`, `about.jpg` — реєстрація
- `chats.jpg` — список чатів
- `conv.jpg` — чат із перекладом та оригіналом
- `prev_uk.jpg`, `prev_fr.jpg` — попередній перегляд перекладу
- `group.jpg` — груповий чат трьома мовами
- `voice.jpg`, `doc.jpg`, `docscreen.jpg` — голосове повідомлення та переклад документа
- `web.jpg` — вебверсія
- `settings.jpg`, `admin.jpg`, `usage.jpg` — налаштування та панель адміністратора

---

## 🧪 Проблеми і рішення

| Проблема | Рішення |
|----------|---------|
| `docker compose` не стартує: «set POSTGRES_PASSWORD in .env» | Створити `.env` з `.env.example` і заповнити паролі |
| Сервер відповідає помилкою про відсутні таблиці | Виконати `make migrate`: міграції не застосовуються під час запуску |
| Не приходить SMS із кодом | У режимі `SMS_PROVIDER=console` код друкується в журналі сервера: `make logs` |
| Переклад має вигляд `[en] текст` | Увімкнено тестовий постачальник; задати `TRANSLATION_PROVIDER=gemini` і `GEMINI_API_KEY`, потім `make restart` |
| Немає кнопки вкладень | Сховище не налаштовано: задати `STORAGE_PROVIDER=memory` (локально) або `r2` з ключами `R2_*` |
| Мобільний застосунок не бачить сервер | У `EXPO_PUBLIC_API_URL` вказати адресу комп’ютера в локальній мережі, а не `localhost` |
| Демо на Render відкривається довго | Безкоштовний сервіс засинає після простою; перший запит триває до хвилини |
| Помилка під’єднання до Neon | Використати пряму адресу (не `-pooler`) і параметр `ssl=require` |

---

## 🧾 Використані джерела / література

- FastAPI — офіційна документація: https://fastapi.tiangolo.com/
- React Native — офіційна документація: https://reactnative.dev/
- Expo — документація: https://docs.expo.dev/
- PostgreSQL 16 — документація: https://www.postgresql.org/docs/16/
- Redis — документація: https://redis.io/docs/latest/
- Gemini API — документація: https://ai.google.dev/gemini-api/docs
- Claude Platform Docs: https://platform.claude.com/docs/en/home
- Amazon S3 — підписані посилання та Signature Version 4: https://docs.aws.amazon.com/AmazonS3/latest/userguide/using-presigned-url.html
- Cloudflare R2 — документація: https://developers.cloudflare.com/r2/
- RFC 6455 The WebSocket Protocol: https://datatracker.ietf.org/doc/html/rfc6455
- Claude Code (Anthropic) — використано для створення програмного коду: моделі Claude Opus 5.5, Sonnet 5.5, Haiku 5.5

---

## Screenshots

| Чат із перекладом | Груповий чат | Переклад документа |
|---|---|---|
| ![Чат](screenshots/conv.jpg) | ![Група](screenshots/group.jpg) | ![Документ](screenshots/docscreen.jpg) |

![Вебверсія](screenshots/web.jpg)