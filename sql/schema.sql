-- =============================================================================
-- Схема базы данных ИС «StyleFlow» (Интернет-магазин одежды)
-- Модуль 1: Проектирование базы данных (ПМ.05)
-- СУБД: MySQL 8.0 / MariaDB 10.4+ (XAMPP / phpMyAdmin)
-- Движок: InnoDB | Кодировка: utf8mb4_unicode_ci
-- =============================================================================

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

-- Удаление существующих таблиц (в порядке, обратном зависимостям)
DROP TABLE IF EXISTS `orders`;
DROP TABLE IF EXISTS `users`;
DROP TABLE IF EXISTS `products`;
DROP TABLE IF EXISTS `statuses`;
DROP TABLE IF EXISTS `roles`;

-- -----------------------------------------------------------------------------
-- 1. Таблица ролей пользователей (`roles`)
-- -----------------------------------------------------------------------------
CREATE TABLE `roles` (
    `id` INT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT 'Первичный ключ роли',
    `code` VARCHAR(32) NOT NULL COMMENT 'Системный код роли (user, admin)',
    `name` VARCHAR(64) NOT NULL COMMENT 'Отображаемое название роли',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uq_roles_code` (`code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Справочник ролей пользователей системы';

-- -----------------------------------------------------------------------------
-- 2. Таблица пользователей (`users`)
-- -----------------------------------------------------------------------------
CREATE TABLE `users` (
    `id` INT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT 'Первичный ключ пользователя',
    `login` VARCHAR(64) NOT NULL COMMENT 'Уникальный логин (латиница/цифры, >= 6 символов)',
    `password_hash` VARCHAR(255) NOT NULL COMMENT 'Хэш пароля (Werkzeug)',
    `full_name` VARCHAR(150) NOT NULL COMMENT 'Фамилия Имя Отчество',
    `phone` VARCHAR(20) NOT NULL COMMENT 'Телефон в формате 8(XXX)XXX-XX-XX',
    `email` VARCHAR(150) NOT NULL COMMENT 'Адрес электронной почты',
    `role_id` INT UNSIGNED NOT NULL DEFAULT 1 COMMENT 'Внешний ключ на таблицу roles',
    `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT 'Дата регистрации',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uq_users_login` (`login`),
    KEY `idx_users_role_id` (`role_id`),
    CONSTRAINT `fk_users_role`
        FOREIGN KEY (`role_id`) REFERENCES `roles` (`id`)
        ON UPDATE CASCADE
        ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Зарегистрированные клиенты и администраторы';

-- -----------------------------------------------------------------------------
-- 3. Таблица каталога одежды (`products`)
-- -----------------------------------------------------------------------------
CREATE TABLE `products` (
    `id` INT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT 'Первичный ключ товара',
    `name` VARCHAR(150) NOT NULL COMMENT 'Наименование позиции одежды',
    `category` VARCHAR(80) NOT NULL COMMENT 'Категория (Куртки, Худи, Джинсы и т.д.)',
    `available_sizes` VARCHAR(32) NOT NULL DEFAULT 'S,M,L,XL' COMMENT 'Доступные размеры',
    `price` DECIMAL(10, 2) NOT NULL COMMENT 'Стоимость единицы товара (руб.)',
    `description` TEXT NULL COMMENT 'Краткое описание модели',
    PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Каталог товаров интернет-магазина одежды';

-- -----------------------------------------------------------------------------
-- 4. Таблица статусов заказа (`statuses`)
-- -----------------------------------------------------------------------------
CREATE TABLE `statuses` (
    `id` INT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT 'Первичный ключ статуса',
    `code` VARCHAR(32) NOT NULL COMMENT 'Системный код статуса',
    `name` VARCHAR(64) NOT NULL COMMENT 'Название статуса для интерфейса',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uq_statuses_code` (`code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Справочник статусов обработки заказов';

-- -----------------------------------------------------------------------------
-- 5. Таблица заказов клиентов (`orders`)
-- -----------------------------------------------------------------------------
CREATE TABLE `orders` (
    `id` INT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT 'Первичный ключ заказа',
    `user_id` INT UNSIGNED NOT NULL COMMENT 'Внешний ключ на клиента (users.id)',
    `product_id` INT UNSIGNED NOT NULL COMMENT 'Внешний ключ на товар (products.id)',
    `status_id` INT UNSIGNED NOT NULL DEFAULT 1 COMMENT 'Внешний ключ на статус (statuses.id)',
    `size` ENUM('S', 'M', 'L', 'XL') NOT NULL COMMENT 'Выбранный размер одежды',
    `delivery_date` DATE NOT NULL COMMENT 'Желаемая дата доставки',
    `payment_method` VARCHAR(40) NOT NULL COMMENT 'Способ оплаты (Онлайн / Карта при получении / Наличные)',
    `total_price` DECIMAL(10, 2) NOT NULL COMMENT 'Итоговая сумма заказа (руб.)',
    `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT 'Дата и время оформления',
    PRIMARY KEY (`id`),
    KEY `idx_orders_user_id` (`user_id`),
    KEY `idx_orders_product_id` (`product_id`),
    KEY `idx_orders_status_id` (`status_id`),
    CONSTRAINT `fk_orders_user`
        FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
        ON UPDATE CASCADE
        ON DELETE CASCADE,
    CONSTRAINT `fk_orders_product`
        FOREIGN KEY (`product_id`) REFERENCES `products` (`id`)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,
    CONSTRAINT `fk_orders_status`
        FOREIGN KEY (`status_id`) REFERENCES `statuses` (`id`)
        ON UPDATE CASCADE
        ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='Заказы покупателей интернет-магазина';

SET FOREIGN_KEY_CHECKS = 1;
