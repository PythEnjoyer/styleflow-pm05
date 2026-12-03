/**
 * Клиентский скрипт ИС «StyleFlow» — Модуль 2 (UX, слайдер, валидация, A11y).
 */

document.addEventListener("DOMContentLoaded", () => {
    initBurgerMenu();
    initToasts();
    initSlider();
    initRegisterValidation();
    initLoginValidation();
});

/* ----------------------------------------------------------------------------
   1. Адаптивное бургер-меню (390x844 px)
   ---------------------------------------------------------------------------- */
function initBurgerMenu() {
    const burgerBtn = document.getElementById("burgerBtn");
    const navMenu = document.getElementById("mainNav");
    if (!burgerBtn || !navMenu) return;

    const toggleMenu = (forceState) => {
        const isOpen =
            typeof forceState === "boolean"
                ? forceState
                : !navMenu.classList.contains("open");
        navMenu.classList.toggle("open", isOpen);
        burgerBtn.setAttribute("aria-expanded", String(isOpen));
    };

    burgerBtn.addEventListener("click", () => toggleMenu());

    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && navMenu.classList.contains("open")) {
            toggleMenu(false);
            burgerBtn.focus();
        }
    });

    navMenu.querySelectorAll("a").forEach((link) => {
        link.addEventListener("click", () => toggleMenu(false));
    });
}

/* ----------------------------------------------------------------------------
   2. Всплывающие уведомления (Toast)
   ---------------------------------------------------------------------------- */
function initToasts() {
    const toasts = document.querySelectorAll(".toast");
    toasts.forEach((toast) => {
        const dismiss = () => {
            toast.classList.add("hiding");
            setTimeout(() => toast.remove(), 260);
        };

        const closeBtn = toast.querySelector(".toast-close");
        if (closeBtn) {
            closeBtn.addEventListener("click", dismiss);
        }

        // Автоматическое скрытие через 5 секунд
        setTimeout(dismiss, 5000);
    });
}

/* ----------------------------------------------------------------------------
   3. Слайдер (4 баннера, автопрокрутка 3 с, кнопки, точки, свайп)
   ---------------------------------------------------------------------------- */
function initSlider() {
    const slider = document.getElementById("heroSlider");
    if (!slider) return;

    const track = slider.querySelector(".slider-track");
    const slides = slider.querySelectorAll(".slide");
    const prevBtn = slider.querySelector(".slider-btn-prev");
    const nextBtn = slider.querySelector(".slider-btn-next");
    const dots = slider.querySelectorAll(".slider-dot");

    if (!track || slides.length === 0) return;

    let currentIndex = 0;
    let timerId = null;
    const INTERVAL_MS = 3000;

    const goToSlide = (index) => {
        currentIndex = (index + slides.length) % slides.length;
        track.style.transform = `translateX(-${currentIndex * 100}%)`;

        dots.forEach((dot, i) => {
            const active = i === currentIndex;
            dot.classList.toggle("active", active);
            dot.setAttribute("aria-current", active ? "true" : "false");
        });
    };

    const startAutoplay = () => {
        stopAutoplay();
        timerId = setInterval(() => goToSlide(currentIndex + 1), INTERVAL_MS);
    };

    const stopAutoplay = () => {
        if (timerId !== null) {
            clearInterval(timerId);
            timerId = null;
        }
    };

    if (prevBtn) {
        prevBtn.addEventListener("click", () => {
            goToSlide(currentIndex - 1);
            startAutoplay();
        });
    }

    if (nextBtn) {
        nextBtn.addEventListener("click", () => {
            goToSlide(currentIndex + 1);
            startAutoplay();
        });
    }

    dots.forEach((dot, idx) => {
        dot.addEventListener("click", () => {
            goToSlide(idx);
            startAutoplay();
        });
    });

    // Пауза при наведении или фокусе с клавиатуры
    slider.addEventListener("mouseenter", stopAutoplay);
    slider.addEventListener("mouseleave", startAutoplay);
    slider.addEventListener("focusin", stopAutoplay);
    slider.addEventListener("focusout", startAutoplay);

    // Поддержка свайпа на смартфоне
    let touchStartX = 0;
    slider.addEventListener(
        "touchstart",
        (e) => {
            touchStartX = e.changedTouches[0].clientX;
            stopAutoplay();
        },
        { passive: true }
    );
    slider.addEventListener(
        "touchend",
        (e) => {
            const diff = e.changedTouches[0].clientX - touchStartX;
            if (Math.abs(diff) > 40) {
                goToSlide(diff < 0 ? currentIndex + 1 : currentIndex - 1);
            }
            startAutoplay();
        },
        { passive: true }
    );

    goToSlide(0);
    startAutoplay();
}

/* ----------------------------------------------------------------------------
   4. Валидация формы регистрации + API-проверка уникальности логина
   ---------------------------------------------------------------------------- */
function setFieldState(input, feedbackEl, state, message) {
    input.classList.remove("is-valid", "is-invalid");
    if (state === "valid") input.classList.add("is-valid");
    if (state === "invalid") input.classList.add("is-invalid");

    if (feedbackEl) {
        feedbackEl.className = "field-feedback";
        if (state === "valid") feedbackEl.classList.add("success");
        if (state === "invalid") feedbackEl.classList.add("error");
        if (state === "checking") feedbackEl.classList.add("checking");
        feedbackEl.textContent = message || "";
    }
}

function initRegisterValidation() {
    const form = document.getElementById("registerForm");
    if (!form) return;

    const loginInput = document.getElementById("login");
    const passwordInput = document.getElementById("password");
    const fullNameInput = document.getElementById("full_name");
    const phoneInput = document.getElementById("phone");
    const emailInput = document.getElementById("email");

    const loginRegex = /^[A-Za-z0-9]{6,}$/;
    const phoneRegex = /^8\(\d{3}\)\d{3}-\d{2}-\d{2}$/;
    const emailRegex = /^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$/;

    let loginIsAvailable = true;
    let debounceTimer = null;

    const checkLoginAvailability = async (val) => {
        const feedback = document.getElementById("loginFeedback");
        if (!loginRegex.test(val)) {
            loginIsAvailable = false;
            setFieldState(
                loginInput,
                feedback,
                "invalid",
                "Только латинские буквы и цифры, минимум 6 символов."
            );
            return false;
        }

        setFieldState(loginInput, feedback, "checking", "Проверяем доступность логина...");
        try {
            const resp = await fetch(
                `/api/check-login?login=${encodeURIComponent(val)}`
            );
            const data = await resp.json();
            if (data.valid && data.available) {
                loginIsAvailable = true;
                setFieldState(loginInput, feedback, "valid", data.message);
                return true;
            } else {
                loginIsAvailable = false;
                setFieldState(loginInput, feedback, "invalid", data.message);
                return false;
            }
        } catch (err) {
            loginIsAvailable = true;
            setFieldState(loginInput, feedback, "", "");
            return true;
        }
    };

    const validatePassword = () => {
        const feedback = document.getElementById("passwordFeedback");
        if (passwordInput.value.length < 8) {
            setFieldState(
                passwordInput,
                feedback,
                "invalid",
                "Пароль должен содержать не менее 8 символов."
            );
            return false;
        }
        setFieldState(passwordInput, feedback, "valid", "Надежная длина пароля.");
        return true;
    };

    const validateFullName = () => {
        const feedback = document.getElementById("fullNameFeedback");
        const val = fullNameInput.value.trim();
        if (val.length < 5 || !val.includes(" ")) {
            setFieldState(
                fullNameInput,
                feedback,
                "invalid",
                "Укажите фамилию и имя (минимум 2 слова)."
            );
            return false;
        }
        setFieldState(fullNameInput, feedback, "valid", "Корректно.");
        return true;
    };

    const validatePhone = () => {
        const feedback = document.getElementById("phoneFeedback");
        const val = phoneInput.value.trim();
        if (!phoneRegex.test(val)) {
            setFieldState(
                phoneInput,
                feedback,
                "invalid",
                "Формат телефона: 8(XXX)XXX-XX-XX"
            );
            return false;
        }
        setFieldState(phoneInput, feedback, "valid", "Корректный номер.");
        return true;
    };

    const validateEmail = () => {
        const feedback = document.getElementById("emailFeedback");
        const val = emailInput.value.trim();
        if (!emailRegex.test(val)) {
            setFieldState(
                emailInput,
                feedback,
                "invalid",
                "Введите корректный Email (например, client@mail.ru)."
            );
            return false;
        }
        setFieldState(emailInput, feedback, "valid", "Корректный Email.");
        return true;
    };

    // Автоматическое форматирование телефона при вводе цифр
    phoneInput.addEventListener("input", () => {
        let digits = phoneInput.value.replace(/\D/g, "");
        if (digits.startsWith("7")) digits = "8" + digits.slice(1);
        if (digits.length > 11) digits = digits.slice(0, 11);

        let formatted = digits;
        if (digits.length > 1) {
            formatted = digits[0] + "(" + digits.slice(1, 4);
            if (digits.length >= 4) formatted += ")" + digits.slice(4, 7);
            if (digits.length >= 7) formatted += "-" + digits.slice(7, 9);
            if (digits.length >= 9) formatted += "-" + digits.slice(9, 11);
        }
        phoneInput.value = formatted;
    });

    loginInput.addEventListener("input", () => {
        clearTimeout(debounceTimer);
        const val = loginInput.value.trim();
        debounceTimer = setTimeout(() => checkLoginAvailability(val), 350);
    });

    passwordInput.addEventListener("blur", validatePassword);
    fullNameInput.addEventListener("blur", validateFullName);
    phoneInput.addEventListener("blur", validatePhone);
    emailInput.addEventListener("blur", validateEmail);

    form.addEventListener("submit", (event) => {
        const loginOk = loginRegex.test(loginInput.value.trim()) && loginIsAvailable;
        if (!loginRegex.test(loginInput.value.trim())) {
            setFieldState(
                loginInput,
                document.getElementById("loginFeedback"),
                "invalid",
                "Только латинские буквы и цифры, минимум 6 символов."
            );
        }
        const okPassword = validatePassword();
        const okName = validateFullName();
        const okPhone = validatePhone();
        const okEmail = validateEmail();

        if (!(loginOk && okPassword && okName && okPhone && okEmail)) {
            event.preventDefault();
            const firstInvalid = form.querySelector(".is-invalid");
            if (firstInvalid) firstInvalid.focus();
        }
    });
}

/* ----------------------------------------------------------------------------
   5. Клиентская валидация формы входа
   ---------------------------------------------------------------------------- */
function initLoginValidation() {
    const form = document.getElementById("loginForm");
    if (!form) return;

    const loginInput = document.getElementById("login");
    const passwordInput = document.getElementById("password");

    form.addEventListener("submit", (event) => {
        let valid = true;

        if (!loginInput.value.trim()) {
            setFieldState(
                loginInput,
                document.getElementById("loginError"),
                "invalid",
                "Введите логин."
            );
            valid = false;
        } else {
            setFieldState(loginInput, document.getElementById("loginError"), "valid", "");
        }

        if (!passwordInput.value) {
            setFieldState(
                passwordInput,
                document.getElementById("passwordError"),
                "invalid",
                "Введите пароль."
            );
            valid = false;
        } else {
            setFieldState(
                passwordInput,
                document.getElementById("passwordError"),
                "valid",
                ""
            );
        }

        if (!valid) {
            event.preventDefault();
            const firstInvalid = form.querySelector(".is-invalid");
            if (firstInvalid) firstInvalid.focus();
        }
    });
}

/* ----------------------------------------------------------------------------
   6. Модуль 3: Модальное окно истории смены статусов (GET /api/orders/<id>/history)
   ---------------------------------------------------------------------------- */
document.addEventListener("DOMContentLoaded", () => {
    initOrderHistoryModal();
});

function initOrderHistoryModal() {
    const modal = document.getElementById("historyModal");
    if (!modal) return;

    const titleEl = document.getElementById("historyModalTitle");
    const bodyEl = document.getElementById("historyModalBody");
    const closeBtn = document.getElementById("historyModalClose");
    let lastTriggerBtn = null;

    const closeModal = () => {
        modal.hidden = true;
        document.body.style.overflow = "";
        if (lastTriggerBtn) {
            lastTriggerBtn.focus();
            lastTriggerBtn = null;
        }
    };

    const escapeHtml = (str) =>
        String(str)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;");

    const openHistory = async (orderId, triggerBtn) => {
        lastTriggerBtn = triggerBtn;
        modal.hidden = false;
        document.body.style.overflow = "hidden";
        titleEl.textContent = `История статусов заказа #${orderId}`;
        bodyEl.innerHTML =
            '<div class="loader-wrap"><div class="loader" aria-hidden="true"></div><span>Загрузка журнала изменений...</span></div>';
        closeBtn.focus();

        try {
            const resp = await fetch(`/api/orders/${encodeURIComponent(orderId)}/history`);
            const data = await resp.json();
            if (!resp.ok) {
                bodyEl.innerHTML = `<div class="alert alert-error">${escapeHtml(
                    data.error || "Не удалось загрузить историю."
                )}</div>`;
                return;
            }

            if (!data.history || data.history.length === 0) {
                bodyEl.innerHTML =
                    '<p class="subtitle">Для этого заказа пока нет записей в журнале.</p>';
                return;
            }

            const itemsHtml = data.history
                .map(
                    (entry) => `
                    <li class="history-item">
                        <div class="history-transition">
                            <span>${escapeHtml(entry.old_status)}</span>
                            <span aria-hidden="true">&rarr;</span>
                            <span class="status-badge status-${escapeHtml(entry.new_status_code)}">
                                ${escapeHtml(entry.new_status)}
                            </span>
                        </div>
                        <div class="history-meta">
                            Изменил: <strong>${escapeHtml(entry.changed_by_name)}</strong>
                            (${escapeHtml(entry.changed_by_login)}) &bull; ${escapeHtml(entry.changed_at)}
                        </div>
                    </li>`
                )
                .join("");

            bodyEl.innerHTML = `
                <p class="subtitle">
                    Товар: <strong>${escapeHtml(data.product_name)}</strong><br>
                    Текущий статус: <strong>${escapeHtml(data.current_status)}</strong>
                </p>
                <ul class="history-list">${itemsHtml}</ul>
            `;
        } catch (err) {
            bodyEl.innerHTML =
                '<div class="alert alert-error">Ошибка сети при загрузке истории заказа.</div>';
        }
    };

    document.querySelectorAll(".js-order-history").forEach((btn) => {
        btn.addEventListener("click", () => {
            const orderId = btn.getAttribute("data-order-id");
            if (orderId) openHistory(orderId, btn);
        });
    });

    closeBtn.addEventListener("click", closeModal);
    modal.addEventListener("click", (event) => {
        if (event.target === modal) closeModal();
    });
    document.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && !modal.hidden) closeModal();
    });
}
