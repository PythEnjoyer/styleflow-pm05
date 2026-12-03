# Чек-лист выполнения Модуля 3 — ИС «StyleFlow» (ПМ.05)

## 1. Доработка базы данных (`sql/schema_v3.sql`, `docs/ERD_v3.puml`)
- [x] Добавлена таблица журнала изменений статусов **`request_log`** (`id`, `order_id`, `old_status_id`, `new_status_id`, `changed_by`, `changed_at`) с внешними ключами `FK`.
- [x] Добавлены индексы для ускорения выборок и поиска:
  - `idx_users_login` (`users.login`)
  - `idx_users_email` (`users.email`)
  - `idx_orders_status` (`orders.status_id`)
  - `idx_orders_user_created` (`orders.user_id, orders.created_at`)
  - `idx_request_log_order` (`request_log.order_id, request_log.changed_at`)
- [x] Добавлены ограничения целостности **`CHECK`**: положительная цена товаров и заказов (`price > 0`, `total_price > 0`), минимальная длина логина (`>= 6`), допустимые способы оплаты.
- [x] Обновлена ER-диаграмма (`docs/ERD_v3.puml`, нотация Crow's Foot).

## 2. Полная интеграция и REST API (`app.py`)
- [x] `GET /api/check-login?login=...` — проверка формата и уникальности логина «на лету».
- [x] `GET /api/orders?status=...&from=...&to=...` — получение списка заказов с фильтрацией (учитывает роль `user`/`admin`).
- [x] `POST /api/orders` — создание нового заказа через JSON API с автоматической записью в `request_log`.
- [x] `GET /api/orders/<id>/history` — получение истории смены статусов заказа из `request_log`.
- [x] Кнопка **«История»** в панели администратора и личном кабинете, загружающая данные асинхронно через `fetch()`.

## 3. Микроанимации и UX
- [x] Плавные `hover`-эффекты на карточках товаров и кнопках (`transition`, `transform: translateY(-1px)`).
- [x] Плавное появление карточек (`@keyframes fadeInUp`), уведомлений (`toastIn`) и модального окна (`modalIn`).
- [x] Индикатор загрузки (CSS-спиннер `.loader`) во время выполнения `fetch()`.
- [x] Доступное модальное окно (`role="dialog"`, `aria-modal="true"`, закрытие по `Esc`, клику по фону и кнопке `×`, возврат фокуса).
- [x] Поддержка системной настройки доступности `@media (prefers-reduced-motion: reduce)`.

## 4. Оптимизация производительности и SEO
- [x] **Минификация статики:**
  - `static/css/styles.css` → `static/css/styles.min.css`: **26.31 КБ → 17.15 КБ (-34.8%)**
  - `static/js/app.js` → `static/js/app.min.js`: **17.73 КБ → 12.02 КБ (-32.2%)**
- [x] **HTTP-кэширование:** для `/static/*` установлен заголовок `Cache-Control: public, max-age=604800, immutable`.
- [x] **Изображения:** первый слайд загружается с `fetchpriority="high"` (ускорение LCP), слайды 2–4 — с `loading="lazy"`, у всех заданы `width="1200" height="500"` (CLS = 0).
- [x] **SEO и валидность HTML5:** добавлен `<meta name="description">`, уникальные `<title>` и один `<h1>` на каждую страницу, подключены `defer`-скрипты.
- [x] **Мобильная версия `390×844 px`:** весь функционал (слайдер, бургер-меню, валидация, фильтры, пагинация и модальное окно истории) проверен без горизонтального скролла.

## 5. Аудит качества (W3C Validator & Google Lighthouse)
- **W3C Markup Validation Service:** проверена семантика HTML5 (0 критических ошибок).
- **Google Lighthouse (Mobile 390×844 / Desktop):** целевые показатели **Performance >= 95**, **Accessibility >= 95**, **Best Practices >= 95**, **SEO >= 95**.
