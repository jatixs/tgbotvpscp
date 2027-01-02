import logging
from functools import cache

from aiogram import F
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from . import config as core_config
from . import shared_state
from .config import get_bot_config_sync, set_bot_config_sync

STRINGS = {
    "ru": {
        "btn_services": "⚙️ Сервисы",
        "web_services_manager_title": "Менеджер сервисов",
        "services_title": "🛠 <b>Управление сервисами</b>",
        "services_no_config": "Нет настроенных сервисов в MANAGED_SERVICES.",
        "services_empty": "❓ <b>Сервисы не найдены</b>\nНи один сервис из белого списка не обнаружен на сервере.",
        "services_manage_header": "Управление системными сервисами и контейнерами.",
        "services_started": "🟢 <b>{name}</b> Успешно запущен.",
        "services_stopped": "🔴 <b>{name}</b> Успешно остановлен.",
        "services_restarted": "🔄 <b>{name}</b> Успешно перезапущен.",
        "services_action_success": "✅ Сервис <b>{service}</b>: {action} выполнен успешно.",
        "services_action_started": "⏳ Выполняю {action} для {name}...",
        "services_error": "❌ Ошибка при выполнении {action} для {name}:\n{error}",
        "web_services_title": "Менеджер сервисов",
        "web_services_empty": "Сервисы не найдены или отключены.",
        "web_services_btn_start": "Запуск",
        "web_services_btn_stop": "Остановка",
        "web_services_btn_restart": "Перезапуск",
        "web_services_edit_title": "Редактировать сервисы",
        "web_services_btn_add": "Добавить",
        "web_services_btn_remove": "Удалить",
        "web_services_none_found": "Сервисы не найдены",
        "web_did_you_mean": "Возможно, вы имели в виду",
        "web_results": "результатов",
        "web_services_global_results": "Доступны для добавления",
        "web_services_confirm_start": "Вы уверены, что хотите запустить {name}?",
        "web_services_confirm_stop": "Вы уверены, что хотите остановить {name}?",
        "web_services_confirm_restart": "Вы уверены, что хотите перезапустить {name}?",
        "web_services_error": "Ошибка",
        "web_services_request_failed": "Запрос не выполнен",
        "web_services_search": "Поиск сервисов...",
        "web_services_info_title": "Информация о сервисе",
        "web_services_info_name": "Имя",
        "web_services_info_type": "Тип",
        "web_services_info_status": "Статус",
        "web_services_info_desc": "Описание",
        "web_services_info_loading": "Загрузка информации...",
        "web_services_info_no_desc": "Описание недоступно",
        "web_services_status_running": "Работает",
        "web_services_status_stopped": "Остановлен",
        "web_services_status_unknown": "Неизвестно",
        "service_action_start": "запуск",
        "service_action_stop": "остановка",
        "service_action_restart": "перезапуск",
        "services_btn_manage": "⚙️ Управление",
        "services_manage_title": "Управление списком сервисов",
        "services_select_to_add": "Выберите сервис для добавления:",
        "services_select_to_remove": "Выберите сервис для удаления:",
        "services_added": "✅ Сервис {name} добавлен",
        "services_removed": "✅ Сервис {name} удалён",
        "services_add_error": "❌ Ошибка добавления: {error}",
        "services_remove_error": "❌ Ошибка удаления: {error}",
        "services_btn_add_service": "➕ Добавить",
        "services_btn_remove_service": "➖ Удалить",
        "services_no_available": "Нет доступных сервисов для добавления",
        "services_no_managed": "Нет сервисов для удаления",
        "auth_method_key": "🔑 По ключу",
        "auth_method_password": "⌨️ По паролю",
        "auth_method_unknown": "❓ Неизвестно",
        "btn_back": "Назад",
        "btn_cancel": "Отмена",
        "btn_back_to_menu": "🔙 Назад в меню",
        "btn_confirm": "Подтвердить",
        "status_enabled": "✅",
        "status_disabled": "❌",
        "group_admins": "Админы",
        "group_users": "Пользователи",
        "group_unknown": "Неизвестно",
        "error_internal": "⚠️ Внутренняя ошибка.",
        "error_unexpected": "⚠️ Произошла ошибка.",
        "error_with_details": "⚠️ Произошла ошибка: {error}",
        "error_parsing_json": "❌ Ошибка при обработке результатов: Неверный формат ответа.\n<pre>{output}</pre>",
        "error_unexpected_json_parsing": "❌ Неожиданная ошибка при обработке результатов: {error}",
        "throttle_message": "⏳ Пожалуйста, подождите {seconds} сек. перед следующим действием.",
        "login_cookie_title": "Приватность и данные",
        "login_cookie_text": "Панель использует cookie для входа в аккаунт и сохраняет настройки интерфейса в браузере.",
        "login_cookie_btn": "Понятно",
        "login_telegram_id_label": "Telegram ID",
        "login_via_telegram_btn": "Войти через Telegram",
        "login_or_id_link": "Magic Link",
        "login_support_title": "Поддержать проект",
        "login_support_desc": "Если вам нравится бот, вы можете поддержать автора через YooMoney.",
        "login_github_tooltip": "Исходный код на GitHub",
        "login_support_tooltip": "Поддержать проект",
        "login_secure_gateway": "Безопасный шлюз",
        "login_insecure_gateway": "Небезопасный шлюз",
        "login_pass_btn": "Вход по паролю",
        "login_back_magic": "Назад к Magic Link",
        "login_or": "ИЛИ",
        "web_telegram_only_tooltip": "Только через Telegram",
        "web_telegram_only_notice": "Включен вход только через Telegram Widget",
        "web_telegram_only_enabled": "Включен режим «Только Telegram». Вход по паролю отключен.",
        "web_telegram_only_disabled": "Режим «Только Telegram» выключен. Все способы входа доступны.",
        "login_btn_back": "Назад",
        "login_support_btn_pay": "Перейти к поддержке (YooMoney)",
        "main_menu_welcome": "👋 Приветствуем! Выберите категорию в меню.",
        "main_menu_return": "📂 Главное меню:",
        "main_menu_settings_text": (
            "⚙️ <b>Настройка меню</b>\n\nНажмите на кнопки, чтобы включить или выключить отображение команд в боте."
        ),
        "cat_monitoring": "📊 Мониторинг",
        "cat_management": "⚙️ Управление",
        "cat_security": "🛡️ Безопасность",
        "cat_tools": "🛠️ Инструменты",
        "cat_settings": "🔧 Настройки бота",
        "cat_choose_action": "📂 Категория: <b>{category}</b>\nВыберите действие:",
        "btn_configure_menu": "🎛 Настроить кнопки",
        "btn_configure_plugins": "🧩 Плагины",
        "plugins_settings_text": (
            "🧩 <b>Управление плагинами</b>\n\nНажмите на плагин или категорию, чтобы включить или выключить расширения "
            "из папки <code>custom/</code>."
        ),
        "plugins_empty_text": (
            "🧩 <b>Управление плагинами</b>\n\nВ папке <code>custom/</code> пока нет установленных плагинов."
        ),
        "plugins_cat_bot_modules": "🤖 Модули бота",
        "plugins_cat_web_routes": "🌐 Веб-плагины",
        "plugins_cat_web_templates": "🎨 Шаблоны WebUI",
        "plugins_btn_enable_all": "✅ Включить все",
        "plugins_btn_disable_all": "❌ Выключить все",
        "language_select": "Пожалуйста, выберите ваш язык:",
        "language_selected": "✅ Язык успешно изменен на русский.",
        "btn_language": "🇷🇺 Язык",
        "main_menu_placeholder": "Выберите опцию в меню...",
        "access_denied_message": (
            "⛔ Вы не являетесь пользователем бота. Ваш ID: <code>{user_id}</code>.\nК командам нет доступа, "
            "обратитесь к администратору."
        ),
        "access_denied_button": "📤 Отправить свой ID администратору",
        "access_denied_generic": "⛔ Доступ запрещен.",
        "access_denied_not_root": "⛔ Эта функция доступна только в режиме 'root'.",
        "access_denied_no_rights": "⛔ У вас нет прав для выполнения этой команды.",
        "default_admin_name": "Главный админ",
        "default_new_user_name": "Новый_{uid}",
        "default_id_user_name": "ID: {uid}",
        "btn_selftest": "🛠 Диагностика системы",
        "btn_traffic": "📡 Трафик сети",
        "btn_uptime": "⏱ Аптайм",
        "btn_reset_uptime": "🔄 Сбросить историю сбоев",
        "uptime_reset_success": "✅ История сбоев успешно сброшена!",
        "btn_speedtest": "🚀 Скорость сети",
        "btn_top": "🔥 Топ процессов",
        "btn_xray": "🩻 Обновление X-ray",
        "btn_sshlog": "📜 SSH-лог",
        "btn_fail2ban": "🔒 Журнал Fail2Ban",
        "btn_logs": "📜 Последние события",
        "btn_users": "👤 Пользователи",
        "btn_vless": "🔗 VLESS-ссылка",
        "btn_update": "🔄 Центр обновлений",
        "btn_optimize": "⚡️ Оптимизация",
        "btn_restart": "♻️ Перезапуск бота",
        "btn_reboot": "🔄 Перезагрузка сервера",
        "btn_notifications": "🔔 Уведомления",
        "btn_client_alerts": "📣 Создать оповещение",
        "btn_nodes": "🖥 Ноды",
        "btn_add_user": "➕ Добавить пользователя",
        "btn_delete_user": "➖ Удалить пользователя",
        "btn_change_group": "🔄 Изменить группу",
        "unrecognized_command": "🤖 <b>Неизвестная команда или текст.</b>",
        "unrecognized_command_fact": (
            "🤖 <b>Неизвестная команда!</b> Но раз уж вы здесь, вот интересный факт:\n\n<i>{fact}</i>"
        ),
        "btn_selftest_refresh": "🔄 Обновить состояние",
        "selftest_refreshed_alert": "Состояние обновлено!",
        "btn_my_id": "🆔 Мой ID",
        "delete_user_button_text": "{user_name} ({group})",
        "delete_self_button_text": "❌ Удалить себя ({user_name}, {group})",
        "btn_group_admins": "👑 Админы",
        "btn_group_users": "👤 Пользователи",
        "users_menu_header": "👤 <b>Управление пользователями</b>:\n\n{user_list}\n\nВыберите действие:",
        "users_list_empty": "Других пользователей нет.",
        "my_id_text": (
            "Ваш ID: <code>{user_id}</code>\n\n<i>(Эта кнопка удалена из главного меню, но вы можете найти ее в меню "
            "'👤 Пользователи')</i>"
        ),
        "my_id_inline_text": "Ваш ID: <code>{user_id}</code>",
        "users_already_here": "Вы уже здесь.",
        "users_add_title": "➕ <b>Добавление пользователя</b>\n\nВведите Telegram ID пользователя:",
        "users_add_exists": "⚠️ Этот пользователь уже добавлен.",
        "users_add_group_prompt": "Отлично. Теперь выберите группу для нового пользователя:",
        "users_add_invalid_id": "⛔ Неверный ID. Пожалуйста, введите числовой Telegram ID.",
        "users_add_fsm_error": "⚠️ Ошибка: Не найден ID пользователя в состоянии FSM.",
        "users_add_success": (
            "✅ Пользователь <b>{user_name}</b> (<code>{user_id}</code>) успешно добавлен в группу <b>{group}</b>."
        ),
        "users_delete_title": "➖ <b>Удаление пользователя</b>\n\nВыберите пользователя для удаления:",
        "users_delete_cant_admin": "⛔ Нельзя удалить главного админа.",
        "users_delete_not_found": "⚠️ Пользователь не найден.",
        "users_delete_success_text": "✅ Пользователь <b>{user_name}</b> удален.\n\nВыберите пользователя для удаления:",
        "users_delete_success_alert": "Пользователь {user_name} удален.",
        "users_delete_self_prompt": (
            "⚠️ <b>Вы уверены, что хотите удалить себя из списка пользователей бота?</b>\nВы потеряете доступ ко всем "
            "командам."
        ),
        "users_delete_self_id_mismatch": "⛔ Ошибка: ID не совпадают.",
        "users_delete_self_success": "✅ Вы успешно удалены из пользователей бота.",
        "users_change_group_title": "🔄 <b>Изменение группы</b>\n\nВыберите пользователя:",
        "users_change_group_invalid": "⚠️ Неверный пользователь или главный админ.",
        "users_change_group_prompt": (
            "Выбран пользователь: <b>{user_name}</b>\nТекущая группа: <b>{group}</b>\n\nВыберите новую группу:"
        ),
        "users_change_group_success_text": (
            "✅ Группа для <b>{user_name}</b> изменена на <b>{group}</b>.\n\nВыберите пользователя:"
        ),
        "users_change_group_success_alert": "Группа для {user_name} изменена.",
        "btn_reboot_confirm": "Да, перезагрузить",
        "btn_reboot_cancel": "Нет, отмена",
        "reboot_confirm_prompt": (
            "⚠️ Вы уверены, что хотите <b>перезагрузить сервер</b>? Все активные соединения будут разорваны."
        ),
        "reboot_confirmed": "✅ Подтверждено. <b>Запускаю перезагрузку сервера</b>...",
        "reboot_error": "⚠️ Ошибка при отправке команды перезагрузки: {error}",
        "restart_start": "♻️ Бот уходит на перезапуск…",
        "restart_error": "⚠️ Ошибка при попытке перезапуска сервиса: {error}",
        "alerts_menu_res": "{status} Ресурсы (CPU/RAM/Disk)",
        "alerts_menu_logins": "{status} Входы SSH",
        "alerts_menu_bans": "{status} Баны (Fail2Ban)",
        "alerts_menu_downtime": "{status} Недоступность нод",
        "notifications_alert_name_downtime": "Даунтайм нод",
        "notifications_alert_name_res": "Ресурсы",
        "notifications_alert_name_logins": "Входы SSH",
        "notifications_alert_name_bans": "Баны",
        "notifications_menu_title": "🔔 <b>Настройка уведомлений</b>\n\nВыберите, какие оповещения вы хотите получать.",
        "notifications_toggle_alert": "Уведомления '{alert_name}' {status}",
        "notifications_status_on": "✅ ВКЛЮЧЕНЫ",
        "notifications_status_off": "❌ ОТКЛЮЧЕНЫ",
        "alert_node_down": "🚨 <b>ОПОВЕЩЕНИЕ: Нода '{name}' НЕДОСТУПНА!</b>\n⏱ Последний отклик: {last_seen}",
        "alert_node_up": "✅ <b>Нода '{name}' восстановилась.</b>\n🟢 Снова в сети.",
        "alert_node_restarting": "🔵 <b>Нода '{name}' перезагружается...</b>",
        "alert_node_cpu_high": (
            "⚠️ <b>Нода '{name}': Высокий CPU!</b>\nНагрузка: <b>{usage}%</b> (Порог: {threshold}%)\n\n🔥 <b>Процессы "
            "(% от всей мощности CPU):</b>\n{processes}"
        ),
        "alert_node_cpu_normal": "✅ <b>Нода '{name}': CPU в норме.</b>\nНагрузка: <b>{usage}%</b>",
        "alert_node_ram_high": (
            "⚠️ <b>Нода '{name}': Высокая RAM!</b>\nЗанято: <b>{usage}%</b> (Порог: {threshold}%)\n\n💾 "
            "<b>Потребление:</b>\n{processes}"
        ),
        "alert_node_ram_normal": "✅ <b>Нода '{name}': RAM в норме.</b>\nЗанято: <b>{usage}%</b>",
        "alert_node_disk_high": (
            "⚠️ <b>Нода '{name}': Мало места на диске!</b>\nЗанято: <b>{usage}%</b> (Порог: {threshold}%)"
        ),
        "alert_node_disk_normal": "✅ <b>Нода '{name}': Место на диске в норме.</b>\nЗанято: <b>{usage}%</b>",
        "alert_ssh_login_detected": (
            "🔔 <b>Обнаружен вход SSH</b>\n\n👤 Пользователь: <b>{user}</b>\n🛡 Способ: <b>{method}</b>\n🌍 IP: <b>{flag} "
            "{ip}</b>\n⏰ Время: <b>{time}</b>{tz}"
        ),
        "alert_f2b_ban_detected": (
            "🛡️ <b>Fail2Ban забанил IP</b>\n\n🌍 IP: <b>{flag} {ip}</b>\n⏰ Время: <b>{time}</b>{tz}"
        ),
        "alert_cpu_high": (
            "⚠️ <b>Превышен порог CPU!</b>\nТекущее использование: <b>{usage:.1f}%</b> (Порог: {threshold}%)\n\n🔥 "
            "<b>Процессы (% от всей мощности CPU):</b>\n{processes}"
        ),
        "alert_cpu_high_repeat": (
            "‼️ <b>CPU все еще ВЫСОКИЙ!</b>\nТекущее использование: <b>{usage:.1f}%</b> (Порог: {threshold}%)\n\n🔥 "
            "<b>Процессы (% от всей мощности CPU):</b>\n{processes}"
        ),
        "alert_cpu_normal": "✅ <b>Нагрузка CPU нормализовалась.</b>\nТекущее использование: <b>{usage:.1f}%</b>",
        "alert_ram_high": (
            "⚠️ <b>Превышен порог RAM!</b>\nТекущее использование: <b>{usage:.1f}%</b> (Порог: {threshold}%)\n\n💾 "
            "<b>Потребление:</b>\n{processes}"
        ),
        "alert_ram_high_repeat": (
            "‼️ <b>RAM все еще ВЫСОКАЯ!</b>\nТекущее использование: <b>{usage:.1f}%</b> (Порог: {threshold}%)\n\n💾 "
            "<b>Потребление:</b>\n{processes}"
        ),
        "alert_ram_normal": "✅ <b>Использование RAM нормализовалось.</b>\nТекущее использование: <b>{usage:.1f}%</b>",
        "alert_disk_high": (
            "⚠️ <b>Превышен порог диска!</b>\nТекущее использование: <b>{usage:.1f}%</b> (Порог: {threshold}%) "
            "{processes}"
        ),
        "alert_disk_high_repeat": (
            "‼️ <b>Диск всё ещё переполнен!</b>\nТекущее использование: <b>{usage:.1f}%</b> (Порог: {threshold}%) "
            "{processes}"
        ),
        "alert_disk_normal": (
            "✅ <b>Использование диска нормализовалось.</b>\nТекущее использование: <b>{usage:.1f}%</b>"
        ),
        "alert_no_users_for_type": "Нет пользователей с включенными уведомлениями типа '{alert_type}'.",
        "alert_sending_to_users": "Отправка алерта типа '{alert_type}' {count} пользователям...",
        "alert_sent_to_users": "Алерт типа '{alert_type}' отправлен {count} пользователям.",
        "update_select_action": "🔄 <b>Центр обновлений</b>\n\nЧто вы хотите обновить?",
        "btn_update_system": "🖥 Система (apt)",
        "btn_node_update_system": "🖥 Обновить систему",
        "btn_check_bot_update": "🤖 Бот (git)",
        "btn_update_bot_now": "🚀 Обновить бота",
        "btn_update_agent_and_nodes": "Обновить агент и ноды",
        "btn_update_agent_only": "Обновить только агент",
        "web_update_confirm": "Обновить агент? Служба агента будет перезапущена.",
        "web_node_client_update_cancel": "Нажмите «Отмена», чтобы обновить только агент.",
        "node_client_update_confirm": (
            "Обновить клиент перечисленных нод до той же ревизии, что и агент? Служба клиента на каждой из этих нод "
            "будет перезапущена.\n\n{nodes}"
        ),
        "node_client_update_plan_expired": "Подтверждение устарело. Проверьте обновления снова.",
        "node_client_update_skipped": (
            "Нод вне списка обновления: {count}. Они недоступны, уже обновляются или требуют ручного обновления "
            "клиента."
        ),
        "node_client_update_list_above": "Нод к обновлению: {count}. Список отправлен отдельными сообщениями.",
        "node_client_update_queued": (
            "Поставлено в очередь {count} из {total} подтверждённых нод. Клиенты получат задачу после запуска "
            "обновлённого агента."
        ),
        "node_client_update_pending": "Ожидает обновления",
        "node_client_update_current": "Уже на нужной ревизии",
        "node_client_update_updated": "Клиент ноды обновлён",
        "node_client_update_failed": "Обновление клиента не удалось. Подробности в журнале службы tg-node.",
        "node_client_update_expired": "Время ожидания обновления истекло",
        "node_client_update_superseded": "Заменено новым заданием",
        "node_client_update_no_eligible": "Нет доступных нод с поддержкой удалённого обновления.",
        "node_client_update_cli_prompt": "Подтвердить обновление этих нод? [y/N] ",
        "bot_update_checking": "🔍 Проверяю наличие обновлений на GitHub...",
        "bot_update_up_to_date": "✅ <b>У вас установлена последняя версия.</b>\nВерсия: {hash}",
        "bot_update_available": (
            "🎉 <b>Доступно обновление!</b>\n\nТекущая: <code>{local}</code>\nНовая: <code>{remote}</code>\n\n📝 <b>Что "
            "нового (коммиты):</b>\n<pre>{log}</pre>"
        ),
        "bot_update_docker_warning": (
            "\n⚠️ <b>Внимание (Docker):</b> Обновление кода внутри контейнера может быть сброшено при пересоздании "
            "контейнера. Для полноценного обновления используйте <code>./deploy.sh</code> на хосте."
        ),
        "bot_update_start": (
            "⏳ <b>Начинаю обновление бота...</b>\n1. Git Pull\n2. Обновление зависимостей\n3. Перезапуск"
        ),
        "bot_update_success": "✅ <b>Бот успешно обновлен!</b>\n♻️ Перезапускаю службу...",
        "bot_update_fail": "❌ <b>Ошибка обновления:</b>\n<pre>{error}</pre>",
        "utils_vless_error": "⚠️ Ошибка при генерации VLESS-ссылки: {error}",
        "utils_docker_ps_error": (
            "Не удалось выполнить 'docker ps'. Убедитесь, что Docker установлен и запущен, и у бота есть "
            "права.\n<pre>{error}</pre>"
        ),
        "watchdog_alert_prefix": "🛡️ <b>Система оповещений (Watchdog)</b>:",
        "watchdog_log_read_error": "Ошибка чтения лога: {error}",
        "watchdog_log_error_found_details": "Обнаружена ОШИБКА: {details}",
        "watchdog_log_error_found_generic": "Обнаружены ошибки (ERROR/CRITICAL) в логе",
        "watchdog_log_exception": "Исключение при чтении лога: {error}",
        "watchdog_status_active_ok": "🚀 <b>Бот запущен!</b>",
        "watchdog_status_active_error": (
            "Сервис <b>{bot_name}</b>: Активен с ошибками 🟠\n\n<b>Детали:</b> {details}\n\nРекомендуется проверить "
            "`bot.log`."
        ),
        "watchdog_status_active_log_fail": "Сервис <b>{bot_name}</b>: Активен 🟢 (Проверка лога не удалась)",
        "watchdog_status_activating": "Сервис <b>{bot_name}</b>: Запускается 🟡",
        "watchdog_status_restarting_bot": "Сервис <b>{bot_name}</b>: Перезапуск службы 🔵",
        "watchdog_status_restarting_wd": (
            "🛡️ <b>Система оповещений (Watchdog)</b>\n\n🔄 <b>Выполняется перезапуск службы...</b>\n🤖 Отслеживание: "
            "<b>{bot_name}</b>"
        ),
        "watchdog_status_down": "Сервис <b>{bot_name}</b>: Недоступен 🔴{reason}",
        "watchdog_status_down_reason": "Причина",
        "watchdog_status_down_failed": "Статус: ошибка",
        "watchdog_restart_fail": (
            "⚠️ Alert-система НЕ СМОГЛА отправить команду перезапуска для <b>{service_name}</b>. Требуется ручная "
            "проверка.\nОшибка: {error}"
        ),
        "watchdog_systemctl_not_found": "⚠️ <code>systemctl</code> не найден. Не могу проверить статус сервиса.",
        "watchdog_check_error": "⚠️ Ошибка проверки статуса сервиса: {error}",
        "wd_downtime": "⏱️ Простой: {value}",
        "wd_uptime": "⚡️ Аптайм: {value}",
        "wd_last_backup": "📦 Последний бэкап: {value}",
        "wd_backup_traffic_none": "Трафик: Нет",
        "wd_backup_traffic_found": "Трафик ({date})",
        "wd_backup_error": "Ошибка: {error}",
        "wd_backup_dir_not_found": "Трафик: Папка не найдена",
        "f2b_log_not_found": "⚠️ Файл лога Fail2Ban не найден: <code>{path}</code>",
        "f2b_log_read_error": "Не удалось прочитать файл лога.",
        "f2b_banned": "Бан",
        "f2b_already_banned": "Уже забанен",
        "f2b_header": "🔒 <b>Последние 10 блокировок IP (Fail2Ban):</b>\n\n{log_output}",
        "f2b_no_bans": "🔒 Нет недавних блокировок IP в логах Fail2Ban.",
        "f2b_read_error_generic": "⚠️ Ошибка при чтении журнала Fail2Ban: {error}",
        "f2b_ban_entry": (
            "🔒 <b>{ban_type}</b>\n🌍 IP: <b>{flag} {ip}</b>\n⏰ Время: <b>{time}</b>{tz}\n🗓️ Дата: <b>{date}</b>"
        ),
        "logs_header": "📜 <b>Последние системные журналы:</b>\n<pre>{log_output}</pre>",
        "logs_read_error": "⚠️ Ошибка при чтении журнала: {error}",
        "logs_docker_secure_not_available": (
            "⛔ Чтение системных логов (journalctl) недоступно в режиме Docker (Secure) из соображений безопасности."
        ),
        "logs_journalctl_not_found": (
            "⚠️ Команда <code>journalctl</code> не найдена. Модуль 'Последние события' не может работать."
        ),
        "logs_journalctl_not_found_in_host": (
            "⚠️ Не удалось найти <code>journalctl</code> на хосте (/host/usr/bin/journalctl или /host/bin/journalctl)."
        ),
        "optimize_start": (
            "⏳ <b>Запускаю оптимизацию системы...</b>\n\nЭто очень долгий процесс (5-15 минут).\nПожалуйста, не "
            "перезапускайте бота и не вызывайте другие команды."
        ),
        "optimize_success": (
            "✅ <b>Оптимизация завершена успешно!</b>\n\n<b>Последние 1000 символов вывода (включая "
            "sysctl):</b>\n<pre>{output}</pre>"
        ),
        "optimize_fail": (
            "❌ <b>Ошибка во время оптимизации!</b>\n\n<b>Код возврата:</b> {code}\n<b>Вывод STDOUT (последние "
            "1000):</b>\n<pre>{stdout}</pre>\n<b>Вывод STDERR (последние 2000):</b>\n<pre>{stderr}</pre>"
        ),
        "optimize_menu_title": (
            "⚡️ <b>Оптимизация системы</b>\n\nВыберите модули для выполнения. Состояние чекбоксов сохраняется для "
            "вашего удобства:"
        ),
        "opt_cmd_0": "📦 Обновление системы (apt)",
        "opt_cmd_1": "🧹 Очистка кэша (journal, tmp)",
        "opt_cmd_2": "🗑️ Удаление Snapd",
        "opt_cmd_3": "🚀 Установка Preload & ZRAM",
        "opt_cmd_4": "⚙️ Тюнинг Sysctl (BBR, tcp)",
        "opt_cmd_5": "🔒 Тюнинг SSH (UseDNS no)",
        "opt_cmd_6": "🌐 Тюнинг Nginx (workers)",
        "opt_cmd_7": "🔄 Systemd daemon-reexec",
        "opt_btn_exec_all": "🚀 Выполнить полностью",
        "opt_btn_exec_sel": "⚡ Оптимизировать выбранное",
        "selftest_gathering_info": "🔍 Собираю сведения о сервере...",
        "selftest_error": "⚠️ Ошибка при сборе системной статистики: {error}",
        "selftest_inet_ok": "✅ Интернет доступен",
        "selftest_inet_fail": "❌ Нет интернета",
        "selftest_nodes_all_online": "✅ Все ноды в сети ({online}/{total})",
        "selftest_nodes_some_offline": "⚠️ {online}/{total} нод в сети",
        "selftest_nodes_none": "✅ Мониторинг нод не активен",
        "selftest_target_nodes": "Ноды",
        "selftest_target_agent": "Агент",
        "selftest_ip_fail": "Не удалось определить",
        "selftest_ssh_source": "(из {source})",
        "selftest_ssh_source_journal": "(из journalctl)",
        "selftest_ssh_header": "\n\n📄 <b>Последний SSH-вход{source}:</b>\n",
        "selftest_ssh_entry": (
            "👤 Пользователь: <b>{user}</b>\n🛡 Способ: <b>{method}</b>\n🌍 IP: <b>{flag} {ip}</b>\n⏰ Время: "
            "<b>{time}</b>{tz}"
        ),
        "selftest_ssh_parse_fail": "Не удалось разобрать строку лога.",
        "selftest_ssh_not_found": "Не найдено записей.",
        "selftest_ssh_read_error": "⏳ Ошибка чтения логов: {error}",
        "selftest_ssh_root_only": "\n\n📄 <b>Последний SSH-вход:</b>\n<i>Информация доступна только в режиме root</i>",
        "btn_memstats_check": "🤖 Проверить потребление бота",
        "callback_stale": "Данные обновились, пожалуйста выберите команду заново",
        "selftest_results_header": "🛠 <b>Состояние сервера:</b>\n\n",
        "selftest_results_body": (
            "📊 Процессор: <b>{cpu_val}</b>{cpu_bot_info}\n💾 ОЗУ: <b>{mem_val}</b>{mem_bot_info}\n💽 Диск: "
            "<b>{disk_val}</b>{disk_bot_info}\n⏱ Время работы: <b>{uptime}</b>\n{inet_status}\n⌛ Задержка "
            "({ping_target}): <b>{ping} мс</b>\n🌐 Внешний IP: <code>{ipv4}</code> / <code>{ipv6}</code>\n📡 Трафик ⬇ "
            "<b>{rx}</b> / ⬆ <b>{tx}</b>{reverse_ptr}"
        ),
        "selftest_reverse_ptr": "🏷 PTR-запись: {ptr}",
        "selftest_bot_cpu_suffix": "из них - бот",
        "selftest_bot_mem_suffix": "- бот",
        "selftest_bot_disk_suffix": "из них - бот",
        "node_selftest_results_body": (
            "📊 Процессор: <b>{cpu_val}</b>\n💾 ОЗУ: <b>{mem_val}</b>\n💽 Диск: <b>{disk_val}</b>\n⏱ Время работы: "
            "<b>{uptime}</b>\n{inet_status}\n⌛ Задержка ({ping_target}): <b>{ping} мс</b>\n🌐 Внешний IP: "
            "<code>{ipv4}</code> / <code>{ipv6}</code>\n📡 Трафик ⬇ <b>{rx}</b> / ⬆ <b>{tx}</b>"
        ),
        "speedtest_start": "🚀 <b>Запуск iperf3...</b>\n\nИщу ближайший сервер. Это может занять до 30-40 секунд.",
        "speedtest_results": (
            "🚀 <b>Результаты теста скорости (iperf3):</b>\n\n⬇️ <b>Скачивание:</b> {dl:.2f} Мбит/с\n⬆️ <b>Отдача:</b> "
            "{ul:.2f} Мбит/с\n⏱️ <b>Пинг:</b> {ping:.2f} мс\n\n🌍 <b>Локация:</b> {server}\n🏢 <b>Сервер:</b> {provider}"
        ),
        "speedtest_fail": "❌ Ошибка при запуске speedtest:\n<pre>{error}</pre>",
        "speedtest_ookla_starting": "🚀 <b>Запуск Speedtest...</b>\n\nЭто может занять до минуты.",
        "speedtest_ookla_results": (
            "🚀 <b>Результаты теста скорости:</b>\n\n⬇️ <b>Скачивание:</b> {dl:.2f} Мбит/с\n⬆️ <b>Отдача:</b> {ul:.2f} "
            "Мбит/с\n⏱️ <b>Пинг:</b> {ping:.1f} мс\n\n🏢 <b>Сервер:</b> {server} ({location})\n🔗 <b>Подробнее:</b> {url}"
        ),
        "speedtest_ookla_parse_error": "❌ Ошибка при обработке результатов speedtest: неверный формат ответа.",
        "speedtest_not_installed": (
            "❌ <b>Speedtest не установлен</b>\n\nДля проведения теста скорости требуется <b>{tool}</b>.\n\nЗапустите "
            "скрипт установки:\n<code>bash &lt;(curl -Ls https://raw.githubusercontent.com/jatixs/tgbotvpscp/main/depl"
            "oy.sh)</code>\n\nВыберите 'Обновить бота' для автоматической установки."
        ),
        "iperf_fetch_error": "⚠️ Не удалось загрузить список серверов iperf3.",
        "iperf_fetch_error_ru": "⚠️ Не удалось загрузить список российских серверов iperf3.",
        "iperf_parse_error_ru": "⚠️ Ошибка разбора списка российских серверов iperf3 (YAML).",
        "iperf_no_servers": "⚠️ Не удалось найти ни одного доступного сервера iperf3.",
        "iperf_not_found": "Ошибка: <b>iperf3</b> не найден.\nУстановите его: <code>sudo apt install iperf3</code>",
        "iperf_timeout": "Ошибка: Тест iperf3 превысил таймаут (сервер {host} не отвечает).",
        "iperf_conn_error_generic": "❌ Ошибка подключения к <b>{host}</b>. Попытка другого сервера...",
        "speedtest_status_geo": "🌍 Определяю геолокацию сервера...",
        "speedtest_status_fetch": "📥 Загружаю список серверов...",
        "speedtest_status_fetch_ru": "📥 Загружаю список российских серверов...",
        "speedtest_status_ping": "⏱️ Ищу лучший сервер по пингу ({count} шт.)...",
        "speedtest_status_testing": "🚀 Тестирую скорость на <b>{host}</b> ({ping} мс)...",
        "speedtest_status_downloading": "🚀 Тестирую скорость на <b>{host}</b> ({ping} мс) ⬇️ Входящий...",
        "speedtest_status_uploading": "🚀 Тестирую скорость на <b>{host}</b> ({ping} мс) ⬆️ Исходящий...",
        "speedtest_progress_ping": "⏱️ Ищу лучший сервер по пингу... ({elapsed}с)",
        "speedtest_progress_downloading": "⬇️ Измеряю входящую скорость... ({elapsed}с)",
        "speedtest_progress_uploading": "⬆️ Измеряю исходящую скорость... ({elapsed}с)",
        "speedtest_progress_ookla": "🚀 Тест скорости (Ookla)... ({elapsed}с)",
        "speedtest_progress_node": "⏳ Тест скорости на ноде <b>{name}</b>... ({elapsed}с)",
        "error_message_edit_failed": "ОШИБКА: Не удалось обновить статусное сообщение.",
        "iperf_all_attempts_failed": "❌ Не удалось выполнить тест скорости после {attempts} попыток.",
        "sshlog_searching": "🔍 Ищу последние 10 событий SSH (вход/провал)...",
        "sshlog_header": "🔐 <b>Последние {count} событий SSH{source}:</b>\n\n{log_output}",
        "sshlog_not_found": "🔐 Не найдено событий SSH (вход/провал){source}.",
        "sshlog_read_error": "⚠️ Ошибка при чтении журнала SSH: {error}",
        "sshlog_entry_success": (
            "✅ <b>Успешный вход</b>\n👤 Пользователь: <b>{user}</b>\n🌍 IP: <b>{flag} {ip}</b>\n⏰ {time}{tz} ({date})"
        ),
        "sshlog_entry_invalid_user": (
            "❌ <b>Неверный пользователь</b>\n👤 Попытка: <b>{user}</b>\n🌍 IP: <b>{flag} {ip}</b>\n⏰ {time}{tz} ({date})"
        ),
        "sshlog_entry_wrong_pass": (
            "❌ <b>Неверный пароль</b>\n👤 Пользователь: <b>{user}</b>\n🌍 IP: <b>{flag} {ip}</b>\n⏰ {time}{tz} ({date})"
        ),
        "sshlog_entry_fail_pam": (
            "❌ <b>Провал (PAM)</b>\n👤 Пользователь: <b>{user}</b>\n🌍 IP: <b>{flag} {ip}</b>\n⏰ {time}{tz} ({date})"
        ),
        "top_header": "🔥 <b>Топ процессов по загрузке CPU:</b>\n\n{output}",
        "web_theme_label": "Тема",
        "web_vibration_label": "Вибрация",
        "web_screenshot_mode": "Режим скриншота",
        "web_screenshot_mode_hint": "Режим скриншота — размытие чувствительных данных",
        "web_screenshot_mode_enabled": "Режим скриншота включён. Чувствительные данные размыты.",
        "web_screenshot_mode_disabled": "Режим скриншота выключен. Чувствительные данные видны.",
        "web_hidden_widgets": "Скрытые виджеты",
        "web_hidden_widgets_empty": "Нет скрытых виджетов",
        "web_save_layout": "Сохранить макет",
        "web_widget_size": "Размер",
        "web_widget_hide": "Скрыть",
        "web_widget_restore": "Восстановить",
        "web_system_logs_title": "Системные логи",
        "top_fail": "❌ Ошибка получения списка процессов:\n<pre>{error}</pre>",
        "traffic_stop": "✅ Мониторинг трафика остановлен.",
        "traffic_menu_return": "🏠 Главное меню:",
        "traffic_start": "📡 <b>Мониторинг трафика</b>\n\n<i>Обновление каждые {interval} сек.</i>",
        "traffic_start_fail": "⚠️ Не удалось запустить мониторинг: {error}",
        "traffic_update_total": "📡 Общий трафик:",
        "traffic_update_speed": "⚡️ Скорость соединения:",
        "traffic_rx": "⬇️ Входящий: {value}",
        "traffic_tx": "⬆️ Исходящий: {value}",
        "traffic_speed_rx": "⬇️ Вх: {speed:.2f} Мбит/с",
        "traffic_speed_tx": "⬆️ Исх: {speed:.2f} Мбит/с",
        "btn_stop_traffic": "⏹ Стоп",
        "traffic_stopped_alert": "Мониторинг трафика остановлен.",
        "update_start": "🔄 Обновляю сервер... Это может занять пару минут.",
        "update_confirm": (
            "⚠️ <b>Обновление системы</b>\n\nБудет выполнена команда:\n<code>sudo apt update && sudo apt upgrade -y && "
            "sudo apt autoremove -y && sudo apt clean</code>\n\nПродолжить?"
        ),
        "btn_confirm_update": "Подтвердить",
        "update_success": "✅ Обновление завершено:\n<pre>{output}</pre>",
        "update_fail": "❌ Ошибка при обновлении (Код: {code}):\n<pre>{error}</pre>",
        "uptime_text": "⏱ Время работы: <b>{uptime}</b>",
        "uptime_fail": "⚠️ Ошибка получения аптайма: {error}",
        "agent_uptime_report": (
            "<b>Аптайм / даунтайм: Главный сервер</b>\nТекущий аптайм сервера: <b>{os_uptime}</b>\nПоследний сбой: "
            "<b>{last_downtime}</b>\nПоследняя перезагрузка: <b>{last_reboot}</b>\nВ сети: "
            "<b>{total_uptime}</b>\nВремя простоя: <b>{total_downtime}</b>\nПростой сети: "
            "<b>{internet_downtime}</b>\nФизический простой: <b>{physical_downtime}</b>"
        ),
        "node_uptime_report": (
            "<b>Аптайм / даунтайм: {name}</b>\nТекущий аптайм сервера: <b>{current_uptime}</b>\nПоследний сбой: "
            "<b>{last_downtime}</b>\nПоследняя перезагрузка: <b>{last_reboot}</b>\nВ сети: "
            "<b>{total_uptime}</b>\nВремя простоя: <b>{total_downtime}</b>\nПростой сети: "
            "<b>{internet_downtime}</b>\nФизический простой: <b>{physical_downtime}</b>{extra}"
        ),
        "node_uptime_not_recorded": "не зафиксировано",
        "node_uptime_status_online": "В сети",
        "node_uptime_status_offline": "Не в сети",
        "node_uptime_status_restarting": "Перезагружается",
        "node_uptime_pending_reason": (
            "⏳ Текущий простой: <b>{current_downtime}</b>\nПричина будет определена после восстановления связи."
        ),
        "node_uptime_rebooting_now": "🔄 Текущий простой из-за перезагрузки: <b>{current_downtime}</b>",
        "vless_prompt_file": (
            "📤 <b>Отправьте файл конфигурации Xray (JSON) ИЛИ ссылку vless://</b>\n\n<i>Важно: JSON-файл должен "
            "содержать рабочую конфигурацию outbound с Reality. Ссылка будет преобразована в JSON для импорта.</i>"
        ),
        "vless_error_not_json": (
            "⛔ <b>Ошибка:</b> Файл должен быть формата <code>.json</code>.\n\nПопробуйте отправить файл еще раз."
        ),
        "vless_prompt_name": (
            "✅ Файл JSON получен.\n\nТеперь <b>введите имя</b> для этой VLESS-ссылки (например, 'My_Server_1'):"
        ),
        "vless_error_file_processing": "⚠️ Произошла ошибка при обработке файла: {error}",
        "vless_error_no_json_session": "⚠️ Ошибка: Данные JSON не найдены в сессии. Попробуйте сначала.",
        "vless_success_caption": "✅ Ваша VLESS-ссылка с именем '<b>{name}</b>' готова:\n\n<code>{url}</code>",
        "vless_success_json_caption": "✅ Файл конфигурации для '<b>{name}</b>' успешно сгенерирован!",
        "vless_menu_return": "🏠 Возврат в главное меню.",
        "vless_error_not_file": "⛔ Пожалуйста, отправьте <b>документ</b> (файл), а не текст.",
        "vless_error_not_text": "⛔ Пожалуйста, отправьте <b>текстовое имя</b>.",
        "xray_detecting": "🔍 Определяю установленный клиент Xray...",
        "xray_detect_fail": (
            "❌ Не удалось определить поддерживаемый клиент Xray (Marzban, Amnezia, 3X-UI). Обновление невозможно."
        ),
        "xray_detected_start_update": (
            "✅ Обнаружен: <b>{client}</b> (контейнер: <code>{container}</code>).\n\nОбновить Xray?"
        ),
        "xray_detected_start_update_native": "✅ Обнаружен: <b>{client}</b>.\n\nОбновить Xray?",
        "btn_confirm_xray_update": "Подтвердить",
        "xray_updating": "🔄 Обновляю {client}... Это может занять пару минут.",
        "xray_update_error": "Процесс обновления {client} завершился с ошибкой:\n<pre>{error}</pre>",
        "xray_update_success": "✅ Xray для <b>{client}</b> успешно обновлен до версии <b>{version}</b>",
        "xray_error_generic": "⚠️ <b>Ошибка обновления Xray:</b>\n\n{error}",
        "xray_version_unknown": "неизвестной",
        "nodes_menu_header": (
            "🖥 <b>Список ваших серверов (нод):</b>\n\nВыберите сервер для просмотра деталей или управления, либо "
            "используйте кнопки ниже:"
        ),
        "node_status_active": "Активен 🟢",
        "node_status_offline": "Не в сети 🔴",
        "node_status_restarting": "Перезагружается 🔵",
        "node_last_seen": "Активность: {time}",
        "node_details_offline": (
            "🔴 <b>Сервер: {name}</b>\nСтатус: <b>Не в сети</b>\nПоследний отклик: <b>{last_seen}</b>\nIP: {ip}\n\n📊 "
            "<b>Последние известные данные:</b>\nЦП: {cpu}%\nОЗУ: {ram}%\nДиск: {disk}%\n\n{uptime_report}"
        ),
        "node_restarting_alert": "🔵 Сервер '{name}' перезагружается. Пожалуйста, подождите 1-2 минуты.",
        "node_management_menu": (
            "🟢 <b>Управление сервером: {name}</b>\nIP: {ip}\nВремя работы: {uptime}\n\nВыберите действие:"
        ),
        "node_cmd_sent": "Команда '{cmd}' отправлена на сервер '{name}'.",
        "node_btn_add": "➕ Добавить ноду",
        "node_btn_delete": "➖ Удалить ноду",
        "node_add_success_token": (
            "✅ <b>Нода создана!</b>\n\nИмя: <b>{name}</b>\nТокен: <code>{token}</code>\n\n<b>Команда для "
            "установки:</b>\n<pre><code class='language-bash'>{command}</code></pre>\n\n<i>Вставьте эту команду в "
            "терминал вашего сервера.</i>"
        ),
        "node_delete_select": "🗑 <b>Удаление ноды</b>\n\nВыберите сервер, который хотите удалить:",
        "node_deleted": "✅ Нода '{name}' успешно удалена.",
        "node_traffic_stopped_alert": "✅ Мониторинг трафика на ноде '{name}' остановлен.",
        "node_btn_rename": "✏️ Переименовать",
        "node_rename_prompt": "Введите новое имя для ноды <b>{name}</b>:",
        "node_rename_success": "✅ Нода успешно переименована в <b>{name}</b>.",
        "node_services_loading": "⏳ Загрузка сервисов...",
        "node_services_empty": "❓ <b>Сервисы на {name}</b>\n\nСервисы не найдены на этом сервере или нода не в сети.",
        "node_services_menu": "⚙️ <b>Сервисы на {name}</b>\n\nВыберите сервис для управления:",
        "node_service_detail": "⚙️ <b>Сервис: {service}</b>\n\nСтатус: {status}\nНода: {node}\n\nВыберите действие:",
        "web_node_rename_success": "Имя обновлено",
        "web_node_rename_error": "Ошибка обновления имени",
        "web_billing_modal_title": "Детали аренды",
        "web_billing_title": "Срок аренды",
        "web_searching": "Поиск…",
        "web_json_parse_error": "Ошибка сервера. Получен ответ в неверном формате. Проверьте соединение и войдите снова.",
        "web_billing_amount": "Стоимость аренды:",
        "web_billing_date": "Ближайший платёж:",
        "web_billing_days_left": "Осталось дней: {days}",
        "web_billing_expired": "Просрочено!",
        "web_billing_not_set": "Не установлена",
        "web_billing_bot_hint": "Управлять настройками оплаты можно в Telegram-боте.",
        "web_billing_active_days": "Активен (осталось {days} дней)",
        "web_billing_status_expired": "Просрочен!",
        "web_billing_badge_days": "{days} дней",
        "web_billing_badge_days_short": "{days} д.",
        "web_billing_status": "Статус:",
        "web_billing_provider": "Провайдер:",
        "web_billing_provider_unknown": "Не определён",
        "web_billing_budget": "Текущий бюджет:",
        "web_billing_per_day": "~{daily}/сут.",
        "web_billing_per_month": "{amount}/мес",
        "web_billing_free": "Бесплатно",
        "web_billing_today": "Сегодня",
        "web_billing_overdue_days": "Просрочен на {days} дн.",
        "web_billing_forecast_title": "Прогноз продления",
        "web_billing_forecast_months": "{months} мес.",
        "web_billing_forecast_until": "до {date}",
        "web_billing_period": "Оплаченный период:",
        "web_billing_period_1": "1 мес.",
        "web_billing_period_3": "3 мес.",
        "web_billing_period_6": "6 мес.",
        "web_billing_period_12": "12 мес. (год)",
        "web_billing_period_suffix_1": "/мес",
        "web_billing_period_suffix_3": "/3 мес",
        "web_billing_period_suffix_6": "/6 мес",
        "web_billing_period_suffix_12": "/год",
        "unit_bytes": "Б",
        "unit_kb": "КБ",
        "unit_mb": "МБ",
        "unit_gb": "ГБ",
        "unit_tb": "ТБ",
        "unit_pb": "ПБ",
        "unit_kib": "КиБ",
        "unit_mib": "МиБ",
        "unit_gib": "ГиБ",
        "unit_tib": "ТиБ",
        "unit_pib": "ПиБ",
        "unit_kbps": "Кбит/с",
        "unit_mbps": "Мбит/с",
        "unit_gbps": "Гбит/с",
        "web_haptics_on": "Тактильная отдача включена",
        "web_haptics_off": "Тактильная отдача отключена",
        "web_haptics_unsupported": "Не поддерживается браузером",
        "unit_year_short": "г",
        "unit_day_short": "д",
        "unit_hour_short": "ч",
        "unit_minute_short": "м",
        "unit_second_short": "с",
        "start_support_message": (
            'Это open-source проект, автор проекта <a href="https://t.me/faridshykhaliev">@faridshykhaliev</a>. При '
            'желании вы можете поддержать автора. Это мотивирует автора продолжать развивать проект.'
        ),
        "start_support_button": " ❤️ Поддержать разработчика",
        "web_add_user_prompt": "Введите Telegram ID пользователя:",
        "web_title": "Web-агент бота",
        "web_dashboard_title": "Панель управления",
        "web_role_owner": "Владелец",
        "web_role_admins": "Админы",
        "web_role_users": "Пользователи",
        "web_agent_stats_title": "Сетевая активность",
        "web_agent_ping_label": "Пинг",
        "web_agent_ping_unit": "мс",
        "web_logs_btn_bot": "Логи бота",
        "web_logs_btn_sys": "Логи сервера",
        "web_logs_btn_bot_short": "Бот",
        "web_logs_btn_sys_short": "Сервер",
        "web_logs_add_service": "Добавить службу в список логов",
        "web_logs_sources_title": "Логи служб",
        "web_logs_tracked_services": "Отслеживаемые службы",
        "web_logs_no_tracked": "Службы ещё не выбраны",
        "web_logs_search_placeholder": "Поиск по всем службам…",
        "web_logs_search_empty": "Ничего не найдено",
        "web_logs_did_you_mean": "Возможно, вы имели в виду:",
        "web_logs_no_running": "Нет запущенных служб. Остановленные ищите через поиск.",
        "web_logs_close_service": "Закрыть логи службы",
        "web_logs_select_service": "Выбрать службу",
        "web_logs_no_services": "Нет доступных служб",
        "web_logs_loading_services": "Загружаем службы…",
        "web_logs_services_error": "Не удалось загрузить службы",
        "web_stats_total": "Всего нод",
        "web_stats_active": "Активные ноды",
        "web_footer_endpoint": "Точка подключения",
        "web_footer_powered": "Работает на",
        "web_traffic_total": "Общий трафик",
        "web_ips_title": "IP-адреса сервера",
        "web_source_ip": "Основной IP",
        "web_additional_ips": "Дополнительные IP",
        "web_add_ip": "Добавить IP",
        "web_no_additional_ips": "Нет дополнительных IP-адресов",
        "web_failed_to_load": "Не удалось загрузить список IP",
        "web_uptime": "Аптайм",
        "web_server_uptime": "Аптайм сервера",
        "web_availability": "Доступность",
        "web_cpu": "Процессор",
        "web_ram": "ОЗУ",
        "web_disk": "Диск",
        "web_rx": "Принято",
        "web_tx": "Отдано",
        "web_download": "ВХОДЯЩИЙ",
        "web_upload": "ИСХОДЯЩИЙ",
        "web_admin_panel": "Панель администратора",
        "web_admin_desc": "Доступны расширенные функции управления сетью.",
        "web_logs_button": "Логи системы",
        "web_settings_button": "Настройки",
        "web_node_mgmt_title": "Управление нодами",
        "web_monitor_btn": "Мониторинг",
        "web_monitor_title": "Открыть мониторинг нод",
        "web_node_details_title": "Детали ноды",
        "web_node_id_label": "ID",
        "web_copied": "Скопировано!",
        "web_copy_ip": "Скопировать IP",
        "web_resources_chart": "Ресурсы (%)",
        "web_network_chart": "Сеть (КБ/с)",
        "web_chart_range_title": "Период графика",
        "web_chart_range_minutes": "Минуты",
        "web_chart_range_hours": "Часы",
        "web_chart_range_days": "Дни",
        "web_chart_range_live": "Живой режим",
        "web_chart_range_no_data": "За этот период данных ещё нет",
        "web_chart_range_step": "Шаг",
        "web_chart_interface": "Сетевой интерфейс",
        "web_chart_all_interfaces": "Все интерфейсы",
        "web_chart_interval_peak": "Измеренные пики за интервал",
        "web_chart_expand": "Развернуть",
        "web_chart_collapse": "Уменьшить",
        "web_logs_title": "Логи",
        "web_refresh": "Обновить",
        "web_loading": "Загрузка...",
        "web_logs_footer": "Показаны последние 300 строк",
        "web_nodes_loading": "Загрузка данных о нодах...",
        "web_no_nodes": "Нет подключенных нод",
        "web_details_hidden": "Детали скрыты",
        "web_log_empty": "Лог пуст",
        "web_logs_protected_desc": "Для просмотра системных логов требуются права администратора.",
        "web_access_denied": "Доступ запрещен",
        "web_access_denied_desc": "У вас нет прав для просмотра этой страницы.",
        "web_error": "Ошибка: {error}",
        "web_conn_error": "Ошибка соединения: {error}",
        "web_settings_page_title": "Настройки",
        "web_back": "Назад",
        "web_notif_section": "Центр уведомлений",
        "web_notif_downtime_desc": "Оповещать, если нода недоступна",
        "web_notif_resources_desc": "CPU/RAM > 90%",
        "web_notif_logins_desc": "Успешные SSH-подключения",
        "web_users_section": "Пользователи",
        "web_add_user_btn": "Добавить",
        "web_add_node_section": "Добавить ноду",
        "web_save_btn": "Сохранить",
        "web_saved_btn": "Сохранено!",
        "web_saving_btn": "Сохранение...",
        "web_create_btn": "Создать",
        "web_user_id": "ID",
        "web_user_name": "Имя",
        "web_user_role": "Роль",
        "web_user_action": "Действие",
        "web_confirm_delete_user": "Удалить пользователя {id}?",
        "web_node_name_placeholder": "Имя сервера",
        "web_node_token": "Токен (сохраните его):",
        "web_node_cmd": "Команда установки:",
        "web_sys_settings_section": "Системные настройки",
        "web_thresholds_title": "Пороги уведомлений (%)",
        "web_intervals_title": "Интервалы (сек)",
        "web_logs_mgmt_title": "Управление логами",
        "web_cpu_threshold": "Порог ЦП",
        "web_ram_threshold": "Порог ОЗУ",
        "web_disk_threshold": "Порог диска",
        "web_traffic_interval": "Обновление трафика",
        "web_services_interval": "Обновление сервисов",
        "web_ping_interval": "Обновление пинга",
        "web_node_timeout": "Таймаут ноды",
        "web_clear_logs_btn": "Очистить логи",
        "web_clear_logs_confirm": "Вы уверены? Это удалит все файлы логов бота и watchdog.",
        "web_logs_cleared": "Логи успешно очищены.",
        "web_no_users": "Нет дополнительных пользователей",
        "error_traffic_interval_low": "Интервал обновления трафика в боте не может быть меньше 5 секунд.",
        "error_traffic_interval_high": "Интервал обновления трафика не может быть больше 100 секунд.",
        "error_services_interval_low": "Интервал проверки сервисов не может быть меньше 2 секунд.",
        "error_ping_interval_low": "Интервал проверки пинга не может быть меньше 10 секунд.",
        "web_logs_clearing": "Очистка...",
        "web_security_section": "Безопасность",
        "web_change_password_title": "Смена пароля Web-панели",
        "web_current_password": "Текущий пароль",
        "web_new_password": "Новый пароль",
        "web_confirm_password": "Подтвердите пароль",
        "web_change_btn": "Сменить пароль",
        "web_pass_changed": "Пароль успешно изменен!",
        "web_pass_mismatch": "Пароли не совпадают",
        "web_login_header": "<b>🔐 Вход в Web-панель</b>",
        "web_login_btn": "Войти",
        "web_reset_header": "<b>🆘 Сброс пароля</b>",
        "web_reset_btn": "🔐 Сбросить",
        "web_reset_traffic_btn": "Сбросить трафик",
        "web_reset_password_title": "Сброс пароля",
        "web_reset_new_password": "Новый пароль",
        "web_reset_confirm_password": "Подтвердите пароль",
        "web_reset_save_btn": "Сохранить пароль",
        "web_reset_hint_length": "Минимум 8 символов",
        "web_reset_hint_number": "Минимум 1 цифра",
        "web_password_weak": "Слабый",
        "web_password_normal": "Средний",
        "web_password_strong": "Надёжный",
        "web_pass_wrong_current": "Неверный текущий пароль",
        "web_hint_cpu_threshold": (
            "Процент использования CPU, при превышении которого будет отправлено уведомление (минимум 50%)."
        ),
        "web_hint_ram_threshold": (
            "Процент использования RAM, при превышении которого будет отправлено уведомление (минимум 50%)."
        ),
        "web_hint_disk_threshold": (
            "Процент заполненности диска, при превышении которого будет отправлено уведомление (минимум 50%)."
        ),
        "web_hint_traffic_interval": "Частота обновления данных о текущей скорости трафика в Telegram (минимум 5 сек).",
        "web_hint_services_interval": "Частота обновления статусов менеджера сервисов в Web-панели (минимум 2 сек).",
        "web_hint_ping_interval": "Частота проверки задержки (пинга) к 8.8.8.8 (минимум 10 сек).",
        "web_hint_node_timeout": (
            "Время в секундах, после которого нода (удалённый сервер) без ответа считается недоступной и "
            "отправляется оповещение (минимум 20 сек)."
        ),
        "web_hint_cpu_usage": "Текущая нагрузка на центральный процессор.",
        "web_hint_ram_usage": "Текущее использование оперативной памяти.",
        "web_hint_disk_usage": "Текущее использование дискового пространства.",
        "web_hint_uptime_bot_uptime": "Аптайм бота",
        "web_hint_uptime_bot_started": "Бот запущен",
        "web_hint_traffic_in": "Входящий по интерфейсам",
        "web_hint_traffic_out": "Исходящий по интерфейсам",
        "web_default_pass_alert": "Установлен стандартный пароль. После входа задайте новый пароль.",
        "web_update_section": "Обновление бота",
        "web_update_check_btn": "Проверить обновления",
        "web_update_available_title": "Доступно обновление!",
        "web_update_info": "Текущая: {local} → Новая: {remote}",
        "web_update_do_btn": "Обновить сейчас",
        "web_update_uptodate": "Установлена последняя версия ({version})",
        "web_update_checking": "Проверка...",
        "web_update_started": "Обновление запущено! Сервер перезагружается, подождите...",
        "web_update_error": "Ошибка обновления: {error}",
        "web_update_placeholder": "Нажмите кнопку для проверки наличия новой версии.",
        "web_nodes_modal_title": "Обновление клиентов нод",
        "web_nodes_modal_subtitle": "Статус клиентов на удалённых серверах",
        "web_nodes_modal_search": "Поиск ноды по имени...",
        "web_nodes_modal_all_updated": "Все ноды обновлены",
        "web_nodes_modal_partial_update": "{pending} из {total} требует обновления",
        "web_nodes_modal_none_updated": "{total} требует обновления",
        "web_nodes_all_updated_badge": "Ноды ({count})",
        "web_nodes_pending_badge": "Ноды: {count} к обн.",
        "web_nodes_failed_badge": "Ноды: {count} ошибка",
        "web_nodes_badge_tooltip": "Нажмите для просмотра списка нод",
        "web_nodes_badge_updated": "Обновлён",
        "web_nodes_badge_pending": "Ожидает",
        "web_nodes_badge_failed": "Ошибка",
        "web_nodes_client_synced": "Нода синхронизирована",
        "web_nodes_client_pending": "Ожидает обновления",
        "web_nodes_client_failed": "Сбой клиента ноды",
        "web_nodes_status_btn": "Статус нод ({count})",
        "web_nodes_modal_total": "Всего",
        "web_nodes_modal_updated": "Обновлено",
        "web_nodes_modal_pending": "Ожидает",
        "web_nodes_modal_failed": "Ошибки",
        "web_nodes_not_found": "Ноды не найдены",
        "web_no_notifications": "Уведомлений пока нет",
        "web_notifications_title": "Уведомления",
        "web_clear_notifications": "Очистить все",
        "web_push_title": "Web Push",
        "web_push_desc": (
            "Фоновые Push-уведомления для браузера и PWA (Android, iOS PWA, ПК) даже при закрытом приложении."
        ),
        "web_push_status_active": "Активно",
        "web_push_status_inactive": "Отключено",
        "web_push_status_waiting": "Ожидание подтверждения",
        "web_push_status_blocked": "Заблокировано",
        "web_push_status_unsupported": "Не поддерживается",
        "web_push_btn_test": "Тест",
        "web_push_btn_revoke": "Отозвать разрешения",
        "web_push_revoke_confirm": "Отозвать все Push-подписки на всех ваших устройствах?",
        "web_push_revoked_success": "Все Push-подписки на устройствах успешно отозваны!",
        "web_push_test_success": "Тестовое уведомление успешно отправлено!",
        "web_push_test_fail": "Не удалось отправить тестовый Push (нет активных подписок)",
        "web_push_test_disabled_hint": "Невозможно отправить тестовое уведомление: включите Web Push",
        "web_push_subscribed": "Web Push уведомления успешно подключены!",
        "web_push_unsubscribed": "Web Push уведомления отключены",
        "web_push_permission_denied": "Разрешение на отправку уведомлений отклонено в браузере",
        "web_push_test_title": "🔔 Тестовое уведомление",
        "web_push_test_body": "Web Push уведомления для панели успешно настроены и работают!",
        "web_sessions_title": "Активные сессии",
        "web_session_current": "Текущая",
        "web_session_revoke": "Завершить",
        "web_logout": "Выйти",
        "web_reset_uptime": "Сбросить историю сбоев",
        "web_reset_uptime_confirm": "Вы уверены, что хотите сбросить историю сбоев и простоя?",
        "web_ip": "IP адрес",
        "web_device": "Устройство",
        "web_last_active": "Вход",
        "web_sessions_view_all": "Просмотреть все",
        "web_sessions_revoke_all": "Завершить все другие сессии",
        "web_sessions_modal_title": "Управление сессиями",
        "web_sessions_revoked_alert": "Все остальные сессии завершены!",
        "web_session_current_label": "Текущая сессия",
        "web_node_delete_confirm": "Удалить эту ноду?",
        "web_search_placeholder": "Поиск...",
        "web_search_nothing_found": "Ничего не найдено",
        "web_session_expired": "Сессия истекла",
        "web_session_expired_desc": (
            "Время вашей сессии истекло или доступ был отозван. Пожалуйста, авторизуйтесь заново."
        ),
        "web_please_relogin": "Пожалуйста, авторизуйтесь заново",
        "web_server_rebooting_desc": "Ожидание восстановления связи с панелью управления...",
        "web_server_restored": "Связь восстановлена!",
        "web_panel_unreachable": "Панель управления недоступна",
        "web_panel_unreachable_desc": "Не удается установить соединение с сервером. Повторная попытка...",
        "web_client_offline": "Отсутствует подключение к интернету",
        "web_client_offline_desc": "Проверьте сетевое соединение Wi-Fi или мобильные данные.",
        "web_client_online": "Подключение к сети восстановлено",
        "web_slow_connection": "Медленное интернет-соединение...",
        "web_slow_connection_desc": "Связь с сервером замедлена, данные могут обновляться с задержкой.",
        "web_check_again": "Проверить сейчас",
        "web_node_status_online": "В сети",
        "web_node_last_seen": "Был в сети: ",
        "web_node_traffic": "Трафик",
        "web_node_speed": "Текущая скорость",
        "web_label_cpu": "ЦП",
        "web_label_ram": "ОЗУ",
        "web_label_disk": "ДИСК",
        "web_label_status": "СТАТУС",
        "web_label_rx": "ВХ",
        "web_label_ping": "Пинг",
        "web_label_tx": "ИСХ",
        "web_time_d": "д",
        "web_time_h": "ч",
        "web_time_m": "м",
        "web_keyboard_title": "Клавиатура бота",
        "web_kb_desc": "Настройте видимость команд в меню бота.",
        "web_kb_btn_config": "Настроить меню",
        "web_kb_enable_all": "Включить все",
        "web_kb_disable_all": "Выключить все",
        "web_kb_modal_title": "Настройка меню бота",
        "web_kb_active": "Активно:",
        "web_kb_done": "Готово",
        "web_kb_cat_monitoring": "📊 Мониторинг",
        "web_kb_cat_security": "🛡️ Безопасность и логи",
        "web_kb_cat_management": "⚙️ Управление",
        "web_kb_cat_system": "🔌 Питание бота",
        "web_kb_cat_tools": "🛠️ Инструменты",
        "web_kb_all_on_alert": "Все кнопки уже включены!",
        "web_kb_all_off_alert": "Все кнопки уже выключены!",
        "web_plugins_title": "Плагины",
        "web_plugins_desc": "Выберите, какие плагины будут активны.",
        "web_plugins_btn_config": "Настроить плагины",
        "web_plugins_enable_all": "Включить все",
        "web_plugins_disable_all": "Выключить все",
        "web_plugins_modal_title": "Настройка плагинов",
        "web_plugins_active": "Активно:",
        "web_plugins_empty": "В папке custom/ пока нет установленных плагинов.",
        "web_plugins_all_on_alert": "Все плагины уже включены!",
        "web_plugins_all_off_alert": "Все плагины уже выключены!",
        "web_plugins_none_alert": "Установленных плагинов не найдено.",
        "login_forgot_pass": "Забыли пароль?",
        "login_reset_title": "Сброс пароля",
        "login_reset_desc": "Введите ваш Telegram ID. Мы отправим ссылку для сброса вам в личные сообщения.",
        "login_btn_send_link": "Отправить ссылку",
        "login_btn_contact_admin": "Написать админу",
        "login_error_user_not_found": "Пользователь не найден в системе.",
        "login_invalid_id": "Введите корректный Telegram ID.",
        "login_password_label": "Пароль",
        "login_missing_password": "Введите пароль.",
        "login_invalid_credentials": "Неверный Telegram ID или пароль. Попробуйте ещё раз.",
        "login_rate_limited": "Слишком много попыток. Повторите через 5 минут.",
        "login_telegram_only": "Вход по паролю отключён. Войдите через Telegram.",
        "login_unavailable": "Не удалось войти. Проверьте соединение и повторите попытку.",
        "login_link_sent_title": "Ссылка отправлена!",
        "login_link_sent_desc": "Проверьте сообщения от бота в Telegram.",
        "reset_page_title": "Установка нового пароля",
        "reset_btn_set": "Установить пароль",
        "reset_success_title": "Пароль изменен!",
        "reset_success_desc": "Теперь вы можете войти с новым паролем.",
        "reset_token_expired": "Ссылка устарела или недействительна.",
        "modal_title_alert": "Внимание",
        "modal_title_confirm": "Подтверждение",
        "modal_title_error": "Ошибка",
        "modal_title_prompt": "Ввод данных",
        "modal_btn_ok": "ОК",
        "modal_btn_cancel": "Отмена",
        "web_brand_name": core_config.TG_BOT_NAME,
        "web_fill_field": "Заполните поле",
        "web_conn_error_short": "Ошибка соед.",
        "web_error_short": "Ошибка",
        "web_success": "Успех",
        "web_top_cpu": "Топ процессов CPU",
        "web_top_ram": "Топ потребителей RAM",
        "web_top_disk": "Топ использования диска",
        "web_uptime_since": "С {date}",
        "web_uptime_pulse": "Импульс проходит при получении данных от сервера. Высота левого пика показывает загрузку процессора, правого — использование ОЗУ.",
        "web_unit_per_sec": "/с",
        "web_log_connecting": "Подключение...",
        "web_no_sessions": "Нет активных сессий",
        "web_error_loading_sessions": "Ошибка загрузки сессий",
        "web_status_restart": "ПЕРЕЗАГРУЗКА",
        "web_click_copy": "Нажмите на текст, чтобы скопировать",
        "web_server_name_placeholder": "Имя сервера",
        "web_weak_conn": "Слабое интернет соединение...",
        "web_conn_problem": "Возможно возникли проблемы с доступом в интернет",
        "web_refresh_stream": "Обновить",
        "web_fatal_conn": "Проблемы с интернет соединением...",
        "web_perf_mode_on": "Облегчённая версия сайта включена",
        "web_perf_mode_off": "Облегчённая версия сайта отключена",
        "web_a11y_mode_on": "Режим для слабовидящих включен",
        "web_a11y_mode_off": "Режим для слабовидящих отключен",
        "web_toggle_perf_mode": "Переключить облегчённый режим",
        "web_toggle_a11y_mode": "Переключить режим для слабовидящих",
        "web_toggle_holiday_mode": "Новогоднее настроение (гирлянда и снег)",
        "web_holiday_mode_on": "Новогоднее настроение включено",
        "web_holiday_mode_off": "Новогоднее настроение выключено",
        "web_edit_ui": "Редактировать интерфейс",
        "web_help_hotkeys": "Справка / горячие клавиши",
        "web_vnc_terminal_title": "SSH-терминал",
        "web_on": "Вкл",
        "web_off": "Выкл",
        "web_server_rebooting": "Восстановление сессии...",
        "web_reloading_page": "Перезагрузка страницы...",
        "pass_strength_weak": "Слабый",
        "pass_strength_fair": "Нормальный",
        "pass_strength_good": "Хороший",
        "pass_strength_strong": "Надежный",
        "pass_hint_title": "Требования к паролю:",
        "pass_req_length": "Минимум 8 символов",
        "pass_req_num": "Минимум одна цифра",
        "pass_req_spec": "Спец. символ (необязательно)",
        "pass_match_error": "Пароли не совпадают",
        "pass_is_empty": "Заполните все поля",
        "web_redirecting": "Перенаправление...",
        "web_logging_in": "Вход в систему...",
        "login_go_to_bot": "Перейти в бот",
        "btn_backups": "💾 Бэкапы",
        "btn_delete": "Удалить",
        "btn_close": "Закрыть",
        "backups_menu_title": "<b>💾 Меню резервного копирования</b>\n\nВыберите категорию данных:",
        "btn_backup_traffic": "📶 Трафик",
        "btn_backup_config": "⚙️ Конфиг",
        "btn_backup_logs": "📜 Логи",
        "btn_backup_nodes": "🖥 Ноды",
        "backup_in_dev": "🛠 Этот раздел находится в разработке.",
        "traffic_backup_explanation": (
            "ℹ️ <b>Как это работает:</b>\n<i>• Бэкапы создаются автоматически каждые {auto_interval}.\n• Вы можете "
            "создать точку восстановления вручную.\n• При перезагрузке трафик восстановится из последнего "
            "файла.</i>\n\n"
        ),
        "traffic_backup_menu_title": "<b>📶 Управление бэкапами трафика</b>",
        "config_backup_explanation": (
            "ℹ️ <b>Как это работает:</b>\n<i>• Бэкапы создаются автоматически каждые {auto_interval}.\n• Сохраняется "
            "снимок директории config.\n• Хранится только 5 последних копий.</i>\n\n"
        ),
        "config_backup_menu_title": "<b>⚙️ Управление бэкапами конфигов</b>",
        "logs_backup_explanation": (
            "ℹ️ <b>Как это работает:</b>\n<i>• Бэкапы создаются автоматически каждые {auto_interval}.\n• Архивируются "
            "журналы из logs (без папок самих бэкапов).\n• Хранится только 5 последних копий.</i>\n\n"
        ),
        "logs_backup_menu_title": "<b>📜 Управление бэкапами логов</b>",
        "nodes_backup_explanation": (
            "ℹ️ <b>Как это работает:</b>\n<i>• Бэкапы создаются автоматически каждые {auto_interval}.\n• Сохраняются "
            "база нод и legacy-файл nodes.json (если есть).\n• Хранится только 5 последних копий.</i>\n\n"
        ),
        "nodes_backup_menu_title": "<b>🖥 Управление бэкапами нод</b>",
        "no_backups": "Нет доступных бэкапов.",
        "btn_create_backup": "➕ Создать бэкап",
        "backup_created": "✅ Бэкап успешно создан.",
        "backup_deleted": "🗑 Бэкап удален.",
        "btn_backup_timer_settings": "⏱ Настройка таймера",
        "btn_backup_delete_menu": "🗑 Удалить бэкап",
        "btn_backup_delete_all": "🧹 Удалить все бэкапы",
        "btn_backup_interval_minus": "➖",
        "btn_backup_interval_plus": "➕",
        "btn_backup_timer_reset": "↺ Сброс таймера",
        "btn_backup_toggle_on": "🟢 ВКЛ автобэкап",
        "btn_backup_toggle_off": "🔴 ОТКЛ автобэкап",
        "btn_restore_backup": "Восстановить",
        "backup_interval_value": "⏱ {value}",
        "backup_interval_disabled": "⏱ ВЫКЛ",
        "backup_interval_disabled_plain": "выключен",
        "backup_interval_status_on": "⏱ Автобэкап: каждые <b>{value}</b>.",
        "backup_interval_status_off": "⏱ Автобэкап: <b>выключен</b> (интервал меньше 30 сек).",
        "backup_interval_changed": "Интервал автобэкапа: {value}.",
        "backup_interval_disabled_notice": "Автобэкап отключен (интервал < 30 сек).",
        "backup_interval_reset_done": "Таймер сброшен к значению по умолчанию: {value}.",
        "backup_toggle_enabled_toast": "Автобэкап включен: каждые {value}.",
        "backup_toggle_disabled_toast": "Автобэкап отключен.",
        "backup_next_due_alert": "Следующее резервное копирование через {value}.",
        "backup_delete_menu_text": (
            "<b>🗑 Удаление бэкапов</b>\n\nВыберите категорию, чтобы удалить или восстановить нужный файл."
        ),
        "backup_delete_all_confirm_text": (
            "⚠️ <b>Подтверждение удаления</b>\n\nВы действительно хотите удалить <b>все</b> бэкапы (трафик, конфиг, "
            "логи, ноды)?"
        ),
        "backup_delete_all_done": "Удалено бэкапов: {count}",
        "backup_restored": "✅ Бэкап успешно восстановлен.",
        "backup_restore_failed": "❌ Не удалось восстановить бэкап.",
        "backup_timer_settings_text": (
            "<b>⏱ Настройка таймера автобэкапов</b>\n\nТекущее значение: <b>{current}</b>\n\n• До 10 минут шаг: 30 "
            "секунд\n• После 10 минут: + удваивает, - делит на 2\n• Если меньше 30 секунд: автобэкап выключен"
        ),
        "time_part_days": "{value} дн",
        "time_part_hours": "{value} ч",
        "time_part_minutes": "{value} мин",
        "time_part_seconds": "{value} сек",
        "backup_file_sent_caption": "📎 Ручной бэкап '{backup_type}' создан и отправлен.",
        "traffic_startup_alert": "🚀 <b>Бот запущен!</b>\n\n💾 <b>Последний бэкап:</b> {last_backup}",
        "utils_bot_restarted": "Бот успешно перезапущен.",
        "utils_server_rebooted": "Сервер успешно перезагружен.",
        "web_traffic_reset_confirm": "Вы уверены, что хотите сбросить статистику трафика до системных значений?",
        "btn_reset_traffic": "🗑 Сброс",
        "traffic_reset_done": "✅ Статистика трафика успешно сброшена.",
        "btn_refresh": "🔄 Обновить",
        "web_clear_notif_confirm": "Очистить все уведомления?",
        "web_notifications_cleared": "Уведомления очищены.",
        "web_logs_cleared_alert": "Логи очищены",
        "web_traffic_reset_no_emoji": "Сброшено",
        "modal_title_info": "Информация",
        "web_logs_empty_title": "Лог пуст",
        "web_logs_empty_desc": "Новых записей не найдено",
        "web_update_started_alert": "Обновление запущено! Страница перезагрузится через 15 секунд.",
        "web_seo_btn_short": "SEO",
        "web_seo_btn_long": "SEO настройки",
        "web_seo_modal_title": "SEO и брендинг",
        "web_seo_favicon_label": "URL фавикона (ICO/PNG)",
        "web_seo_title_label": "Заголовок WebUI",
        "web_seo_desc_label": "Мета-описание",
        "web_seo_keywords_label": "Ключевые слова",
        "web_seo_lock_label": "Больше не редактировать",
        "web_seo_lock_desc": "Если отметить эту опцию, кнопка настроек исчезнет навсегда.",
        "web_meta_lock_confirm": (
            "ВНИМАНИЕ: Вы собираетесь заблокировать SEO настройки навсегда. Кнопка SEO настроек исчезнет, и вы "
            "больше не сможете изменить эти данные. Продолжить?"
        ),
        "web_seo_btn_default": "По умолчанию",
        "web_seo_paste_help": "Можно вставить картинку (Ctrl+V)",
        "web_image_pasted": "Изображение вставлено из буфера обмена!",
        "web_image_uploaded": "Изображение успешно загружено!",
        "web_meta_success": "Мета-данные успешно обновлены.",
        "web_meta_locked_alert": "Настройки сохранены и ЗАБЛОКИРОВАНЫ навсегда. Перезагрузка...",
        "login_access_denied": "Доступ запрещен",
        "login_unauthorized": (
            "Пользователь <b>@{username}</b> не авторизован.<br><br>Пожалуйста, попросите администратора добавить "
            "ваш ID: <b>{id}</b>"
        ),
        "login_webapp_auth_failed": "Ошибка авторизации через Web App",
        "login_webapp_auth_error": "Ошибка авторизации Web App",
        "traffic_report_node": (
            "📡 <b>Трафик:</b>\n⬇️ Входящий: {rx}\n⬆️ Исходящий: {tx}\n\n⚡️ <b>Скорость:</b>\n⬇️ {speed_rx} Мбит/с\n⬆️ "
            "{speed_tx} Мбит/с"
        ),
        "node_response_template": "🖥 <b>Ответ от {name}:</b>\n\n{text}",
        "notif_menu_title": "🔔 <b>Центр уведомлений</b>\n\nВыберите раздел управления:",
        "notif_btn_global": "🌐 Глобальные настройки",
        "notif_btn_nodes": "🖥 Настройки по нодам",
        "notif_global_title": (
            "🌐 <b>Глобальные настройки</b>\n\nЭти настройки применяются ко всем нодам, если для них не заданы "
            "индивидуальные правила."
        ),
        "notif_nodes_list_title": "🖥 <b>Выберите ноду для настройки:</b>",
        "notif_node_settings_title": (
            "⚙️ <b>Настройки ноды: {name}</b>\n\nВключите или выключите уведомления конкретно для этого сервера."
        ),
        "notif_override_on": "Индивидуальные настройки для '{name}' сохранены.",
        "notif_btn_toggle_all_agent": "🤖 Вкл/выкл все для агента",
        "notif_btn_toggle_all_nodes": "🌐 Вкл/выкл все для нод",
        "notif_all_agent_switched": "Уведомления агента: {status}",
        "notif_all_nodes_switched": "Глобальные уведомления нод: {status}",
        "alert_ssh_login_node": (
            "🔔 <b>Вход SSH на ноде</b>\n🌐 <b>Нода:</b> {node_name}\n👤 <b>Пользователь:</b> {user}\n🛡 <b>Способ:</b> "
            "{method}\n🌍 <b>IP:</b> {ip_flag} {ip}\n⏰ <b>Время:</b> {node_time} ({node_tz}) / 📍 {server_time} "
            "{server_tz}"
        ),
        "alert_agent_down": (
            "🚨 <b>КРИТИЧНОЕ: Главный агент (основной сервер) НЕДОСТУПЕН!</b>\n\n🌐 <b>Сообщено нодой:</b> "
            "{node_name}\n💭 <b>Статус:</b> Агент недоступен (heartbeat не отправляется)\n⚠️ <b>Действие:</b> Проверьте "
            "доступность основного сервера и услуги бота"
        ),
        "alert_agent_recovered": (
            "✅ <b>Главный агент восстановлен!</b>\n\n💚 <b>Статус:</b> Все ноды успешно подключились к агенту\n📡 "
            "<b>Система стабилизована</b>"
        ),
        "web_nodes_monitor_title": "Мониторинг нод",
        "web_nodes_monitor_mass_actions": "Массовые действия",
        "web_nodes_monitor_select_all": "Выбрать все",
        "web_nodes_monitor_deselect_all": "Снять выделение",
        "web_nodes_monitor_mass_selftest": "Тест системы",
        "web_nodes_monitor_mass_reboot": "Перезагрузка",
        "web_nodes_monitor_search": "Поиск по имени...",
        "web_nodes_monitor_filter_all": "Все",
        "web_nodes_monitor_filter_online": "В сети",
        "web_nodes_monitor_filter_offline": "Не в сети",
        "web_nodes_monitor_filter_restarting": "Перезагрузка",
        "web_nodes_monitor_filter_btn": "Фильтры",
        "web_nodes_monitor_filter_title": "Фильтры и сортировка",
        "web_nodes_monitor_filter_status": "Статус",
        "web_nodes_monitor_filter_cpu_load": "Нагрузка CPU",
        "web_nodes_monitor_filter_high": "Высокая",
        "web_nodes_monitor_filter_medium": "Средняя",
        "web_nodes_monitor_filter_low": "Низкая",
        "web_nodes_monitor_filter_sort_by": "Сортировка",
        "web_nodes_monitor_filter_sort_name": "По имени",
        "web_nodes_monitor_filter_sort_cpu": "По CPU",
        "web_nodes_monitor_filter_sort_ram": "По RAM",
        "web_nodes_monitor_filter_sort_ping": "По пингу",
        "web_nodes_monitor_filter_sort_custom": "Вручную",
        "web_nodes_monitor_filter_reset": "Сбросить",
        "web_nodes_monitor_filter_apply": "Применить",
        "web_nodes_monitor_no_nodes": "Нет нод для отображения",
        "web_nodes_monitor_no_nodes_desc": "Добавьте ноду в настройках или измените фильтры",
        "web_nodes_monitor_online": "В сети",
        "web_nodes_monitor_offline": "Не в сети",
        "web_nodes_monitor_cpu": "ЦП",
        "web_nodes_monitor_ram": "ОЗУ",
        "web_nodes_monitor_disk": "Диск",
        "web_nodes_monitor_traffic_in": "Входящий",
        "web_nodes_monitor_traffic_out": "Исходящий",
        "web_nodes_monitor_uptime": "Аптайм",
        "web_avail_header": "История доступности",
        "web_uptime_history_7d": "История доступности за 7 дней",
        "web_avail_status": "Статус",
        "web_avail_online": "🟢 В сети",
        "web_avail_offline": "🔴 Не в сети",
        "web_agent_uptime_os": "Текущий аптайм сервера",
        "web_agent_downtime": "Простой",
        "web_uptime_7d_ago": "7 дней назад",
        "web_uptime_today": "Сегодня",
        "web_uptime_interval_6h": "Интервал: 6 ч",
        "web_uptime_operational": "Доступен",
        "web_uptime_internet_outage": "Сбой сети",
        "web_uptime_physical_outage": "Физический простой",
        "web_uptime_no_data": "Нет информации",
        "web_uptime_no_data_desc": "Мониторинг еще не велся",
        "web_uptime_no_outages": "Без сбоев (100%)",
        "web_uptime_net_downtime": "Простой сети",
        "web_uptime_phys_downtime": "Физический простой",
        "web_nodes_monitor_current_uptime": "Текущий аптайм сервера",
        "web_nodes_monitor_last_outage": "Последний сбой",
        "web_nodes_monitor_last_reboot": "Последняя перезагрузка",
        "web_nodes_monitor_total_uptime": "В сети",
        "web_nodes_monitor_total_downtime": "Общий простой",
        "web_nodes_monitor_internet_downtime": "Простой сети",
        "web_nodes_monitor_physical_downtime": "Физический простой",
        "web_nodes_monitor_outage_pending": "Причина будет определена после восстановления связи",
        "web_nodes_monitor_outage_rebooting": "Текущий простой вызван перезагрузкой",
        "web_nodes_monitor_details": "Подробнее",
        "web_nodes_monitor_detail_title": "Детали ноды",
        "web_nodes_monitor_tab_stats": "Статистика",
        "web_nodes_monitor_tab_services": "Сервисы",
        "web_nodes_monitor_tab_commands": "Команды",
        "web_nodes_monitor_resources_chart": "Ресурсы",
        "web_nodes_monitor_network_chart": "Сеть",
        "web_nodes_monitor_quick_actions": "Быстрые действия",
        "web_nodes_monitor_btn_selftest": "Диагностика",
        "web_nodes_monitor_btn_reboot": "Перезагрузка сервера",
        "web_nodes_monitor_btn_traffic": "Трафик",
        "web_nodes_monitor_btn_speedtest": "Тест скорости",
        "web_nodes_monitor_services_loading": "Загрузка сервисов...",
        "web_nodes_monitor_no_services": "Сервисы не найдены",
        "web_nodes_monitor_service_start": "Запуск",
        "web_nodes_monitor_service_stop": "Остановка",
        "web_nodes_monitor_service_restart": "Перезапуск",
        "web_nodes_monitor_confirm_reboot": "Вы уверены, что хотите перезагрузить этот сервер?",
        "node_reboot_confirm": "⚠️ Перезагрузить сервер <b>{name}</b>?\n\nСервер будет временно недоступен.",
        "node_update_confirm": (
            "⚠️ Обновить систему на сервере <b>{name}</b>?\n\nОбновление может занять некоторое время."
        ),
        "node_service_restart_confirm": (
            "⚠️ Перезапустить сервис <b>{service}</b> на сервере <b>{name}</b>?\n\nСервис будет временно недоступен."
        ),
        "web_nodes_monitor_confirm_mass_reboot": "Вы уверены, что хотите перезагрузить выбранные серверы?",
        "web_nodes_monitor_confirm_mass_command": "Выполнить {command} на {count} серверах?",
        "web_nodes_monitor_confirm_service": "Выполнить {action} для сервиса {name}?",
        "web_nodes_monitor_command_sent": "Команда отправлена",
        "web_commands_sent": "Команды отправлены на выбранные серверы",
        "web_reboot_sent": "Команда перезагрузки отправлена",
        "web_node_modal_loading": "Загрузка...",
        "web_nodes_monitor_error": "Произошла ошибка",
        "web_nodes_monitor_select_nodes": "Выберите хотя бы один сервер",
        "web_live": "В реальном времени",
        "web_show_more": "Показать ещё",
        "web_show_less": "Скрыть",
        "web_node_restarting": "Перезагрузка",
        "web_notif_btn_global": "Глобальные настройки",
        "web_notif_btn_nodes": "Настройки по нодам",
        "web_notif_btn_global_subtitle": "Агент + общие правила",
        "web_notif_btn_nodes_subtitle": "Индивидуальные правила",
        "web_notif_global_group_agent": "Главный сервер (агент)",
        "web_notif_global_group_nodes": "Удаленные серверы (ноды)",
        "web_notif_source_agent": "Агент",
        "web_notif_source_node": "Нода",
        "web_notif_node_label": "Нода",
        "web_notif_nodes_list_title": "Выберите ноду для индивидуальной настройки:",
        "web_notif_node_settings_title": (
            "Индивидуальные настройки переопределяют глобальные правила для этого сервера."
        ),
        "web_notif_menu_desc": (
            "Здесь вы можете гибко настроить систему уведомлений. Глобальные правила действуют для главного сервера "
            "и всех нод по умолчанию. Если вам нужно переопределить алерты для конкретной ноды — перейдите в "
            "индивидуальные настройки."
        ),
        "web_terminal_btn": "Терминал",
        "web_terminal_title": "Web-терминал (SSH)",
        "web_terminal_ip": "IP-адрес:",
        "web_terminal_user": "Имя пользователя:",
        "web_terminal_pass": "Пароль:",
        "web_terminal_connect": "Подключить",
        "web_terminal_disconnect": "Отключить",
        "web_terminal_status_disconnected": "Отключен",
        "web_terminal_status_connecting": "Подключение...",
        "web_terminal_status_connected": "Подключен",
        "web_terminal_error": "Ошибка подключения",
        "web_vnc_select_server": "Выберите сервер",
        "web_terminal_port": "Порт:",
        "web_terminal_auth_method": "Метод авторизации:",
        "web_terminal_password_auth": "Пароль",
        "web_terminal_key_auth": "SSH Ключ",
        "web_terminal_key": "Закрытый ключ (RSA/Ed25519):",
        "web_terminal_key_select": "Выбрать файл",
        "web_terminal_passphrase": "Пароль ключа (Passphrase):",
        "web_terminal_passphrase_title": "Пароль закрытого ключа",
        "web_terminal_passphrase_desc": "Закрытый ключ зашифрован. Введите пароль (passphrase) для расшифровки:",
        "web_terminal_passphrase_submit": "Расшифровать и войти",
        "web_terminal_passphrase_set": "Пароль ключа задан",
        "web_terminal_passphrase_clear": "Сбросить пароль ключа",
        "web_terminal_remember": "Запомнить метод входа для этого IP",
        "web_terminal_copy": "Копировать",
        "web_terminal_cut": "Вырезать",
        "web_terminal_paste": "Вставить",
        "web_hotkey_rmb": "ПКМ (клик правой)",
        "web_hotkey_context_menu": "Контекстное меню",
        "web_btn_got_it": "Понятно",
        "web_optional": "необязательно",
        "web_toggle_visibility": "Показать / скрыть",
        "web_terminal_banner": "Telegram VPS Control Panel - Web Терминал",
        "web_terminal_welcome_hint": "Введите данные подключения в меню настроек для продолжения.",
        "web_terminal_connecting_to": "Подключение к",
        "web_terminal_connection_closed": "Соединение закрыто.",
        "web_terminal_err_ws": "Ошибка WebSocket соединения",
        "web_terminal_err_ws_short": "Ошибка WebSocket.",
        "web_terminal_err_invalid_ip": "Пожалуйста, укажите корректный IP",
        "web_terminal_err_invalid_user": "Пожалуйста, укажите имя пользователя",
        "web_terminal_err_missing_host_user": "Не указан хост или имя пользователя",
        "web_terminal_err_access_denied": "Доступ запрещен: неизвестный хост",
        "web_terminal_err_invalid_key": "Неверный SSH-ключ",
        "web_terminal_err_bcrypt_required": (
            "Для расшифровки OpenSSH-ключа с KDF требуется библиотека bcrypt. Установите её: pip install bcrypt"
        ),
        "web_terminal_err_passphrase_required": (
            "Требуется пароль закрытого ключа (passphrase) или введен неверный пароль"
        ),
        "web_terminal_passphrase_placeholder": "Пароль (passphrase)",
        "web_terminal_unit_hour": "ч",
        "web_terminal_unit_min": "м",
        "web_ping_error_title": "Ошибка: пинг не возможен",
        "web_ping_error_desc": "Система не смогла измерить сетевую задержку ни основным, ни резервным методом.",
        "web_ping_how_to_fix_btn": "Как исправить?",
        "web_ping_fix_tcp": (
            "Выбран режим <b>TCP</b>.<br><br>1. Убедитесь, что фаервол вашего провайдера не блокирует исходящий "
            "трафик на порт <b>53</b>.<br>2. Убедитесь, что утилита <code>ping</code> установлена (система пыталась "
            "сделать фолбек на ICMP, но он тоже не сработал)."
        ),
        "web_ping_fix_http": (
            "Выбран режим <b>HTTP</b>.<br><br>1. Убедитесь, что сервер имеет выход в интернет (порт "
            "<b>443</b>).<br>2. Убедитесь, что утилита <code>ping</code> установлена (система пыталась сделать "
            "фолбек на ICMP, но он тоже не сработал)."
        ),
        "web_ping_target_title": "Цель пинга",
        "web_ping_target_internal": "Внутренняя сеть",
        "web_ping_target_internal_short": "Внутр. сеть",
        "web_ping_target_internal_desc": "Пинг до ваших нод",
        "web_ping_target_no_nodes": "Нет активных нод для этого режима",
        "web_apply": "Применить",
        "billing_setup": "Настроить биллинг",
        "billing_change_amount": "Изменить сумму",
        "billing_change_currency": "Изменить валюту",
        "billing_currency_eur": "Евро (€)",
        "billing_currency_usd": "Доллар ($)",
        "billing_currency_rub": "Рубль (₽)",
        "billing_currency_success": "Валюта изменена на {currency}!",
        "billing_shift_date": "Сдвинуть дату оплаты",
        "billing_prompt_amount": "Введите новую сумму к оплате:",
        "billing_prompt_date_shift": "На сколько дней сдвинуть дату оплаты? (Введите число или выберите вариант)",
        "billing_notification": (
            "⚠️ Напоминание об оплате! Сервер: {node_name} ({provider}). К оплате: {amount} {currency} до {date}."
        ),
        "btn_billing": "💳 Биллинг",
        "billing_toggle_reminder": "Уведомление об оплате",
        "billing_payment_reminder": "⚠️ <b>Напоминание об оплате</b>\nСервер: {name}\nСумма: {amount}\nДата оплаты: {date}",
        "billing_date_not_set": "Не установлена",
        "billing_invalid_amount": "Введите сумму числом.",
        "billing_invalid_date": "Введите число дней или корректную дату (ДД.ММ.ГГГГ).",
        "billing_free": "Бесплатно",
        "billing_date_past_error": "Дата не может быть в прошлом. Введите дату не раньше сегодняшней.",
        "billing_menu_text": "💳 <b>{name}</b>\n\n💰 <b>Сумма к оплате:</b> {amount}\n📅 <b>Ближайший платёж:</b> {date}",
        "billing_menu_text_node": (
            "💳 <b>{name}</b>\n🏢 <b>Провайдер:</b> {provider}\n\n💰 <b>Сумма к оплате:</b> {amount}\n📅 <b>Ближайший "
            "платёж:</b> {date}"
        ),
        "billing_forecast_btn": "📊 Прогноз",
        "billing_change_period": "Изменить период",
        "billing_select_period_prompt": "Выберите оплаченный период:",
        "billing_period_1": "1 мес.",
        "billing_period_3": "3 мес.",
        "billing_period_6": "6 мес.",
        "billing_period_12": "12 мес. (год)",
        "billing_period_suffix_1": "/мес",
        "billing_period_suffix_3": "/3 мес",
        "billing_period_suffix_6": "/6 мес",
        "billing_period_suffix_12": "/год",
        "billing_period_success": "Период оплаты обновлён!",
        "billing_provider_unknown": "Не определён",
        "billing_line_provider": "🏢 <b>Провайдер:</b> {provider}",
        "billing_line_amount": "💰 <b>Сумма к оплате:</b> {amount}",
        "billing_line_date": "📅 <b>Ближайший платёж:</b> {date}",
        "billing_line_budget": "💵 <b>Текущий бюджет:</b> {budget} (~{daily}/сут.)",
        "billing_days_remaining": "осталось: {days} дн.",
        "billing_days_today": "сегодня",
        "billing_days_overdue": "просрочено: {days} дн.",
        "billing_forecast_no_amount": "Сумма к оплате не задана. Укажите её, чтобы рассчитать прогноз.",
        "billing_forecast_free": "Сервер бесплатный (0 в месяц). Прогноз оплаты не требуется.",
        "billing_forecast_popup_header": "📊 Прогноз оплаты\nТариф: {amount} (~{daily}/сут.)",
        "billing_forecast_popup_row_dated": "{months} мес: {amount} → {date}",
        "billing_forecast_popup_row": "{months} мес: {amount}",
        "menu_button_expired": "⌛ Кнопка устарела. Откройте меню заново через /menu.",
        "billing_menu_header": "💳 <b>Биллинг серверов</b>\nВыберите сервер для настройки оплаты:",
        "master_server_name": "Мой сервер (агент)",
        "alert_agent_name": "Основной сервер",
        "alert_agent_network_issue": "🟠 Проблемы с сетью",
        "alert_node_status_restarting": "🔄 Перезагрузка",
        "alert_node_status_offline": "🔴 Недоступен",
        "alert_node_status_online": "🟢 Онлайн",
        "alert_nodes_back": "✅ <b>Снова в сети:</b> {names}",
        "alert_nodes_unavailable": "⚠️ <b>Временно недоступны:</b> {names}",
        "alert_nodes_summary": "<b>Текущий статус серверов:</b>",
        "alert_node_broadcast_down": (
            "⚠️ <b>Внимание, технические неполадки!</b>\nУзел <b>{node_name}</b> стал временно "
            "недоступен.\n\n<b>Текущий статус серверов:</b>\n{list}"
        ),
        "alert_node_broadcast_up": (
            "✅ <b>Отличные новости!</b>\nУзел <b>{node_name}</b> снова в сети и работает в штатном "
            "режиме!\n\n<b>Текущий статус серверов:</b>\n{list}"
        ),
        "alert_btn_settings": "⚙️ Настройки",
        "alert_welcome_new": (
            "👋 Добро пожаловать!\n\nВы подписались на уведомления от администратора.\n⚠️ <b>Внимание:</b> писать боту "
            "можно только <b>в ответ</b> на сообщения от администратора (используйте функцию Telegram «Ответить» / "
            "«Reply»).\nОбычные сообщения бот не принимает."
        ),
        "alert_welcome_existing": (
            "✅ Вы уже подписаны на уведомления.\n⚠️ Напоминаем: чтобы написать нам, используйте функцию «Ответить» на "
            "любое сообщение от администратора."
        ),
        "alert_settings_text": (
            "⚙️ <b>Настройки уведомлений</b>\n\nЗдесь вы можете выбрать, от каких серверов получать автоматические "
            "системные уведомления."
        ),
        "alert_reply_error_not_reply": (
            "⚠️ Ошибка: пожалуйста, используйте функцию <b>«Ответить»</b> (Reply) на сообщение от администратора, "
            "чтобы мы получили ваш ответ."
        ),
        "alert_reply_error_self": (
            "⚠️ Ошибка: Вы ответили на своё собственное сообщение. Пожалуйста, ответьте на сообщение от администратора."
        ),
        "alert_reply_error_bot": (
            "⚠️ Ошибка: Вы ответили на системное сообщение бота. Пожалуйста, ответьте на сообщение от администратора."
        ),
        "alert_flood_wait": "⏳ Пожалуйста, подождите несколько секунд перед отправкой следующего сообщения.",
        "alert_msg_sent": "✅ Сообщение отправлено.",
        "alert_btn_notifications_disabled": "🔕 Уведомления: отключены",
        "alert_btn_notifications_enabled": "🔔 Уведомления: включены",
        "alert_btn_mute_all_on": "🔕 Все сообщения: заглушены",
        "alert_btn_mute_all_off": "🔔 Все сообщения: включены",
        "alert_btn_broadcasts_on": "🔔 Рассылки: включены",
        "alert_btn_broadcasts_off": "🔕 Рассылки: отключены",
        "alert_mute_all_warning": (
            "🤫 <b>Режим абсолютной тишины активирован?</b>\n\nВы точно уверены, что хотите заглушить <b>все</b> "
            "сообщения?\n\nВ этот чат перестанут приходить не только объявления, но и <b>реальные сигналы тревоги об "
            "инцидентах и падении серверов</b>! Датацентр может пылать синим пламенем, а вы будете спать богатырским "
            "сном и узнаете обо всём последним.\n\nЗаглушить всё?"
        ),
        "alert_btn_confirm_mute": "✅ Ок",
        "alert_btn_cancel_mute": "❌ Отмена",
        "alert_mute_all_confirmed": "🔕 Все сообщения заглушены. Тишина и покой!",
        "alert_mute_all_cancelled": "🔔 Заглушение отменено.",
        "alert_unmuted_all_notify": "🔔 Уведомления включены!",
        "alert_broadcast_err_unsupported": (
            "⚠️ <b>Данный тип сообщения не поддерживается для рассылки.</b>\n\nПожалуйста, используйте обычный текст "
            "или медиа (фото, видео, документ, аудио, голос, видеозаметку, стикер, анимацию или опрос)."
        ),
        "alert_reaction_notify": (
            "❤️ <b>Реакция на сообщение</b>\n👤 <b>{user_name}</b> ({username_str})\n🆔 ID: "
            "<code>{user_id}</code>\n━━━━━━━━━━━━━━━━━━━━━━━━\nРеакция: <b>{reaction}</b>"
        ),
        "alert_reaction_removed": (
            "💔 <b>Реакция снята</b>\n👤 <b>{user_name}</b> ({username_str})\n🆔 ID: "
            "<code>{user_id}</code>\n━━━━━━━━━━━━━━━━━━━━━━━━\nБыло: {old_reaction}"
        ),
        "alert_poll_answer_notify": (
            "📊 <b>Ответ в опросе</b>\n👤 <b>{user_name}</b> ({username_str})\n🆔 ID: "
            "<code>{user_id}</code>\n━━━━━━━━━━━━━━━━━━━━━━━━\n<b>Опрос:</b> {question}\n<b>Выбор:</b> <b>{options}</b>"
        ),
        "alert_poll_answer_retracted": (
            "📊 <b>Отзыв голоса в опросе</b>\n👤 <b>{user_name}</b> ({username_str})\n🆔 ID: "
            "<code>{user_id}</code>\n━━━━━━━━━━━━━━━━━━━━━━━━\n<b>Опрос:</b> {question}\n<i>Клиент отменил свой "
            "голос.</i>"
        ),
        "alert_poll_results_header": "📊 <b>Результаты опроса:</b>\n<i>«{question}»</i>\n",
        "alert_poll_total_voters": "👥 Всего проголосовало: <b>{total}</b>",
        "alert_reactions_header": "❤️ <b>Реакции подписчиков:</b>\n",
        "alert_reactions_total": "✨ Всего реакций: <b>{total}</b>",
        "alert_btn_refresh": "🔄 Обновить",
        "node_btn_alert_bot": "Alert Bot",
        "alert_admin_title": "📣 <b>Alert Module — Панель управления</b>",
        "alert_admin_subscribers_count": "👥 Подписчиков: <b>{count}</b>",
        "alert_admin_bot_status": "🤖 Alert Bot: <b>{status}</b>",
        "alert_status_active": "активен",
        "alert_status_inactive": "не активен",
        "alert_admin_choose_action": "Выберите действие:",
        "alert_btn_broadcast": "📣 Рассылка",
        "alert_btn_subscribers": "👥 Подписчики {label}",
        "alert_label_count": "({count} чел.)",
        "alert_label_empty": "(пусто)",
        "alert_btn_delete_broadcast": "🗑 Удалить рассылку {label}",
        "alert_btn_reply": "💬 Ответить",
        "alert_btn_back_to_panel": "🔙 В панель управления",
        "alert_btn_confirm_del_all": "🗑 Да, удалить у всех",
        "alert_btn_back_to_list": "🔙 Назад к списку",
        "alert_btn_revoke_all": "🗑 Отозвать (удалить у всех)",
        "alert_btn_pin_on": "📌 Закрепить: ДА",
        "alert_btn_pin_off": "📌 Закрепить: НЕТ",
        "alert_btn_sound_on": "🔔 Со звуком",
        "alert_btn_sound_off": "🔕 Без звука",
        "alert_btn_add_button": "🔘 Добавить кнопку",
        "alert_btn_button_info": "🔘 Кнопка: {info}…",
        "alert_btn_send_all": "✅ Отправить всем",
        "alert_btn_edit": "✏️ Редактировать",
        "alert_broadcast_params_title": (
            "⚠️ <b>Параметры рассылки</b>\n\n👥 Получателей: <b>{count}</b>\n📌 Закрепить у всех: "
            "<b>{pin}</b>\n{sound}\n{button}\n\nНастройте параметры ниже и нажмите <b>Отправить всем</b>:"
        ),
        "alert_sound_line_silent": "\n🔕 Доставка: <b>без звука</b>",
        "alert_sound_line_loud": "\n🔔 Доставка: <b>со звуком</b>",
        "alert_button_line_set": "\n🔘 Кнопка: <b>{title}</b> (<code>{url}</code>)",
        "alert_button_line_unset": "\n🔘 Кнопка: <i>не задана</i>",
        "alert_yes": "Да",
        "alert_no": "Нет",
        "alert_admin_access_denied": "⛔ Нет доступа",
        "alert_admin_no_subscribers": "📭 Нет подписчиков для рассылки.",
        "alert_broadcast_prompt": (
            "📣 <b>Рассылка</b>\n\nПодписчиков: <b>{count}</b>\n\nОтправьте сообщение для рассылки (текст, фото, видео "
            "и т.д.):"
        ),
        "alert_subscribers_title": (
            "📣 <b>Alert Module — Подписчики</b>\n\n👥 Всего: <b>{total}</b>\n📄 Страница {page} из "
            "{total_pages}\n\n{list}\n"
        ),
        "alert_subscribers_empty": (
            "📣 <b>Alert Module — Панель управления</b>\n\n📭 Подписчиков пока нет.\n\nВыберите действие:"
        ),
        "alert_button_setup_prompt": (
            "🔘 <b>Настройка кнопки для рассылки</b>\n\nОтправьте текст кнопки и ссылку через разделитель "
            "<code>|</code>:\n<code>Пример: Наш канал | https://t.me/telegram</code>\n\nИли отправьте <code>-</code> "
            "(дефис), чтобы удалить кнопку."
        ),
        "alert_button_err_invalid_url": (
            "⚠️ Некорректная ссылка! Ссылка должна начинаться с <code>http://</code>, <code>https://</code> или "
            "<code>tg://</code>"
        ),
        "alert_button_err_format": (
            "⚠️ Формат: <code>Текст кнопки | https://ссылка</code> или <code>-</code> чтобы убрать."
        ),
        "alert_bot_not_active": "⚠️ Alert Bot не активен.",
        "alert_broadcast_starting": "📤 Рассылка запущена...",
        "alert_broadcast_progress": "⏳ <b>Рассылка запущена...</b>\nПожалуйста, подождите.",
        "alert_broadcast_finished": (
            "✅ <b>Рассылка завершена</b>\n\n📤 Успешно: <b>{sent_ok}</b>\n❌ Ошибок: <b>{sent_fail}</b>\n\nВыберите "
            "действие:"
        ),
        "alert_history_empty": "📭 История рассылок пуста (нет активных сообщений).",
        "alert_history_title": (
            "🗑 <b>Удаление сообщений у клиентов</b>\n\nВыберите рассылку, которую требуется удалить из личных "
            "сообщений у всех подписчиков:\n"
        ),
        "alert_broadcast_not_found": "⚠️ Рассылка не найдена или уже удалена.",
        "alert_delete_confirm_prompt": (
            "🗑 <b>Удаление рассылки у клиентов</b>\n\n📅 Дата: <b>{date}</b>\n💬 Текст/медиа: <i>{preview}</i>\n👥 "
            "Получателей: <b>{recipients}</b>{extra}\n\n⚠️ Это сообщение будет безвозвратно удалено у всех "
            "{recipients} подписчиков. Продолжить?"
        ),
        "alert_deleting_progress_notice": "⏳ Удаляю рассылку у всех подписчиков…",
        "alert_broadcast_err_unsupported_notice": "⚠️ Этот тип сообщения не поддерживается для рассылки.",
        "alert_deleting_progress": "⏳ <b>Удаление сообщений у всех подписчиков...</b>\nПожалуйста, подождите.",
        "alert_delete_result": (
            "<b>Результат удаления рассылки</b>\n\n🗑 Удалено сообщений: <b>{del_ok}</b>\n"
            "⚠️ Не удалось удалить: <b>{del_fail}</b>\n\nВыберите действие:"
        ),
        "alert_reply_prompt": (
            "✏️ <b>Ответ клиенту</b> <code>{user_id}</code>\n\nОтправьте ваш ответ (текст, фото, голосовое и т.д.):"
        ),
        "alert_reply_client_not_found": "⚠️ Ошибка: ID клиента не найден.",
        "alert_reply_bot_inactive": "⚠️ Alert Bot не активен — ответ невозможен.",
        "alert_reply_success": "✅ <b>Ответ отправлен</b> клиенту <code>{user_id}</code>.",
        "alert_reply_fail": "❌ Ошибка отправки <code>{user_id}</code>: {error}",
        "alert_ticket_header": (
            "📨 <b>Вам ответили на оповещение</b>\n👤 <b>{user_name}</b> ({username_str})\n🆔 ID: "
            "<code>{user_id}</code>\n━━━━━━━━━━━━━━━━━━━━━━━━\n"
        ),
        "alert_fsm_button_cancelled": "Ввод кнопки отменен.",
        "alert_fsm_cancelled": "Отменено.",
        "alert_user_info_not_admin": (
            "📣 <b>Alert Bot</b>\n\nЭтот раздел предназначен для отправки обращений администратору.\nВаши обращения "
            "можно направлять напрямую нашему боту."
        ),
        "alert_btn_client_lang": "🌐 Язык: 🇷🇺 русский",
        "btn_page_prev": "⬅️",
        "btn_page_next": "➡️",
        "node_page_prev": "⬅️ Назад к мониторингу",
        "node_page_next": "➡️ Настройки и управление",
    },

    "en": {
        "btn_services": "⚙️ Services",
        "web_services_manager_title": "Services Manager",
        "services_title": "🛠 <b>Services Manager</b>",
        "services_no_config": "No services configured in MANAGED_SERVICES.",
        "services_empty": "❓ <b>No services found</b>\nNo services from the whitelist were found on the server.",
        "services_manage_header": "Manage your system services and containers.",
        "services_started": "🟢 <b>{name}</b> has been started successfully.",
        "services_stopped": "🔴 <b>{name}</b> has been stopped successfully.",
        "services_restarted": "🔄 <b>{name}</b> has been restarted successfully.",
        "services_action_success": "✅ Service <b>{service}</b>: {action} completed successfully.",
        "services_action_started": "⏳ Executing {action} for {name}...",
        "services_error": "❌ Error executing {action} for {name}:\n{error}",
        "web_services_title": "Services Manager",
        "web_services_empty": "No services found or enabled.",
        "web_services_btn_start": "Start",
        "web_services_btn_stop": "Stop",
        "web_services_btn_restart": "Restart",
        "web_services_edit_title": "Edit Services",
        "web_services_btn_add": "Add",
        "web_services_btn_remove": "Remove",
        "web_services_none_found": "No services found",
        "web_did_you_mean": "Did you mean",
        "web_results": "results",
        "web_services_global_results": "Available to add",
        "web_services_confirm_start": "Are you sure you want to start {name}?",
        "web_services_confirm_stop": "Are you sure you want to stop {name}?",
        "web_services_confirm_restart": "Are you sure you want to restart {name}?",
        "web_services_error": "Error",
        "web_services_request_failed": "Request failed",
        "web_services_search": "Search services...",
        "web_services_info_title": "Service Information",
        "web_services_info_name": "Name",
        "web_services_info_type": "Type",
        "web_services_info_status": "Status",
        "web_services_info_desc": "Description",
        "web_services_info_loading": "Loading information...",
        "web_services_info_no_desc": "Description not available",
        "web_services_status_running": "Running",
        "web_services_status_stopped": "Stopped",
        "web_services_status_unknown": "Unknown",
        "service_action_start": "start",
        "service_action_stop": "stop",
        "service_action_restart": "restart",
        "services_btn_manage": "⚙️ Manage",
        "services_manage_title": "Manage services list",
        "services_select_to_add": "Select service to add:",
        "services_select_to_remove": "Select service to remove:",
        "services_added": "✅ Service {name} added",
        "services_removed": "✅ Service {name} removed",
        "services_add_error": "❌ Error adding: {error}",
        "services_remove_error": "❌ Error removing: {error}",
        "services_btn_add_service": "➕ Add",
        "services_btn_remove_service": "➖ Remove",
        "services_no_available": "No available services to add",
        "services_no_managed": "No services to remove",
        "auth_method_key": "🔑 Public Key",
        "auth_method_password": "⌨️ Password",
        "auth_method_unknown": "❓ Unknown",
        "btn_back": "Back",
        "btn_cancel": "Cancel",
        "btn_back_to_menu": "🔙 Back to menu",
        "btn_confirm": "Confirm",
        "status_enabled": "✅",
        "status_disabled": "❌",
        "group_admins": "Admins",
        "group_users": "Users",
        "group_unknown": "Unknown",
        "error_internal": "⚠️ Internal error.",
        "error_unexpected": "⚠️ Error occurred.",
        "error_with_details": "⚠️ Error: {error}",
        "error_parsing_json": "❌ JSON Error.",
        "error_unexpected_json_parsing": "❌ Parsing error: {error}",
        "throttle_message": "⏳ Wait {seconds}s.",
        "login_cookie_title": "Privacy & Data",
        "login_cookie_text": "The panel uses cookies for sign-in and stores interface preferences in your browser.",
        "login_cookie_btn": "Got it",
        "login_telegram_id_label": "Telegram ID",
        "login_via_telegram_btn": "Login via Telegram",
        "login_or_id_link": "Magic Link",
        "login_support_title": "Support the Project",
        "login_support_desc": "If you like the bot, you can support the author via YooMoney.",
        "login_github_tooltip": "Source code on GitHub",
        "login_support_tooltip": "Support the project",
        "main_menu_welcome": "👋 Hi! Select a category.",
        "main_menu_return": "📂 Main menu:",
        "main_menu_settings_text": "⚙️ <b>Menu Configuration</b>\n\nClick buttons to toggle visibility in the bot.",
        "cat_monitoring": "📊 Monitoring",
        "cat_management": "⚙️ Management",
        "cat_security": "🛡️ Security",
        "cat_tools": "🛠️ Tools",
        "cat_settings": "🔧 Bot Settings",
        "cat_choose_action": "📂 Category: <b>{category}</b>\nSelect action:",
        "btn_configure_menu": "🎛 Configure Buttons",
        "btn_configure_plugins": "🧩 Plugins",
        "plugins_settings_text": (
            "🧩 <b>Plugin Management</b>\n\nTap a plugin or category to enable or disable extensions from the "
            "<code>custom/</code> directory."
        ),
        "plugins_empty_text": (
            "🧩 <b>Plugin Management</b>\n\nNo plugins are currently installed in the <code>custom/</code> directory."
        ),
        "plugins_cat_bot_modules": "🤖 Bot Modules",
        "plugins_cat_web_routes": "🌐 WebUI Plugins",
        "plugins_cat_web_templates": "🎨 WebUI Templates",
        "plugins_btn_enable_all": "✅ Enable All",
        "plugins_btn_disable_all": "❌ Disable All",
        "language_select": "Select language:",
        "language_selected": "✅ Language changed to English.",
        "btn_language": "🇬🇧 Language",
        "main_menu_placeholder": "Select option...",
        "access_denied_message": "⛔ Access denied. ID: <code>{user_id}</code>.",
        "access_denied_button": "📤 Send ID to Admin",
        "access_denied_generic": "⛔ Access denied.",
        "access_denied_not_root": "⛔ Root only.",
        "access_denied_no_rights": "⛔ No rights.",
        "default_admin_name": "Admin",
        "default_new_user_name": "New_{uid}",
        "default_id_user_name": "ID: {uid}",
        "btn_selftest": "🛠 System Diagnostics",
        "btn_traffic": "📡 Traffic",
        "btn_uptime": "⏱ Uptime",
        "btn_reset_uptime": "🔄 Reset Outage History",
        "uptime_reset_success": "✅ Outage history successfully reset to system values!",
        "btn_speedtest": "🚀 Speedtest",
        "btn_top": "🔥 Top",
        "btn_xray": "🩻 Update X-ray",
        "btn_sshlog": "📜 SSH Log",
        "btn_fail2ban": "🔒 Fail2Ban Log",
        "btn_logs": "📜 Logs",
        "btn_users": "👤 Users",
        "btn_vless": "🔗 VLESS Link",
        "btn_update": "🔄 Update Center",
        "btn_optimize": "⚡️ Optimize",
        "btn_restart": "♻️ Restart Bot",
        "btn_reboot": "🔄 Reboot Server",
        "btn_notifications": "🔔 Notifications",
        "btn_client_alerts": "📣 Create Alert",
        "btn_nodes": "🖥 Nodes",
        "btn_add_user": "➕ Add User",
        "btn_delete_user": "➖ Delete User",
        "btn_change_group": "🔄 Change Group",
        "unrecognized_command": "🤖 <b>Unknown command or text.</b>",
        "unrecognized_command_fact": (
            "🤖 <b>Unknown command!</b> But since you're here, here's an interesting fact:\n\n<i>{fact}</i>"
        ),
        "btn_selftest_refresh": "🔄 Update status",
        "selftest_refreshed_alert": "Status updated!",
        "btn_my_id": "🆔 My ID",
        "delete_user_button_text": "{user_name} ({group})",
        "delete_self_button_text": "❌ Delete self ({user_name}, {group})",
        "btn_group_admins": "👑 Admins",
        "btn_group_users": "👤 Users",
        "users_menu_header": "👤 <b>User Management</b>:\n\n{user_list}\n\nSelect an action:",
        "users_list_empty": "No other users found.",
        "my_id_text": (
            "Your ID: <code>{user_id}</code>\n\n<i>(This button was removed from the main menu, but you can find it in "
            "the '👤 Users' menu)</i>"
        ),
        "my_id_inline_text": "Your ID: <code>{user_id}</code>",
        "users_already_here": "You are already here.",
        "users_add_title": "➕ <b>Add User</b>\n\nEnter the user's Telegram ID:",
        "users_add_exists": "⚠️ This user is already added.",
        "users_add_group_prompt": "Great. Now select a group for the new user:",
        "users_add_invalid_id": "⛔ Invalid ID. Please enter a numeric Telegram ID.",
        "users_add_fsm_error": "⚠️ Error: User ID not found in FSM state.",
        "users_add_success": (
            "✅ User <b>{user_name}</b> (<code>{user_id}</code>) successfully added to group <b>{group}</b>."
        ),
        "users_delete_title": "➖ <b>Delete User</b>\n\nSelect a user to delete:",
        "users_delete_cant_admin": "⛔ Cannot delete the Main Admin.",
        "users_delete_not_found": "⚠️ User not found.",
        "users_delete_success_text": "✅ User <b>{user_name}</b> deleted.\n\nSelect a user to delete:",
        "users_delete_success_alert": "User {user_name} deleted.",
        "users_delete_self_prompt": (
            "⚠️ <b>Are you sure you want to remove yourself from the bot's user list?</b>\nYou will lose access to "
            "all commands."
        ),
        "users_delete_self_id_mismatch": "⛔ Error: IDs do not match.",
        "users_delete_self_success": "✅ You have been successfully removed from the bot users.",
        "users_change_group_title": "🔄 <b>Change Group</b>\n\nSelect a user:",
        "users_change_group_invalid": "⚠️ Invalid user or Main Admin.",
        "users_change_group_prompt": (
            "Selected user: <b>{user_name}</b>\nCurrent group: <b>{group}</b>\n\nSelect a new group:"
        ),
        "users_change_group_success_text": (
            "✅ Group for <b>{user_name}</b> changed to <b>{group}</b>.\n\nSelect a user:"
        ),
        "users_change_group_success_alert": "Group for {user_name} changed.",
        "btn_reboot_confirm": "Yes, reboot",
        "btn_reboot_cancel": "No, cancel",
        "reboot_confirm_prompt": (
            "⚠️ Are you sure you want to <b>reboot the server</b>? All active connections will be lost."
        ),
        "reboot_confirmed": "✅ Confirmed. <b>Issuing server reboot</b>...",
        "reboot_error": "⚠️ Error sending reboot command: {error}",
        "restart_start": "♻️ Bot is restarting…",
        "restart_error": "⚠️ Error trying to restart service: {error}",
        "alerts_menu_res": "{status} Resources",
        "alerts_menu_logins": "{status} SSH",
        "alerts_menu_bans": "{status} Bans",
        "alerts_menu_downtime": "{status} Downtime",
        "notifications_alert_name_downtime": "Node Downtime",
        "notifications_alert_name_res": "Resources",
        "notifications_alert_name_logins": "SSH Auth",
        "notifications_alert_name_bans": "Bans",
        "notifications_menu_title": "🔔 <b>Notification Settings</b>\n\nChoose which alerts you want to receive.",
        "notifications_toggle_alert": "Notifications '{alert_name}' {status}",
        "notifications_status_on": "✅ ENABLED",
        "notifications_status_off": "❌ DISABLED",
        "alert_node_down": "🚨 <b>ALERT: Node '{name}' is DOWN!</b>\n⏱ Last seen: {last_seen}",
        "alert_node_up": "✅ <b>Node '{name}' recovered (Up).</b>\n🟢 Online now.",
        "alert_node_restarting": "🔵 <b>Node '{name}' is restarting...</b>",
        "alert_node_cpu_high": (
            "⚠️ <b>Node '{name}': High CPU!</b>\nUsage: <b>{usage}%</b> (Threshold: {threshold}%)\n\n🔥 <b>Processes (% "
            "of total CPU capacity):</b>\n{processes}"
        ),
        "alert_node_cpu_normal": "✅ <b>Node '{name}': CPU normal.</b>\nUsage: <b>{usage}%</b>",
        "alert_node_ram_high": (
            "⚠️ <b>Node '{name}': High RAM!</b>\nUsage: <b>{usage}%</b> (Threshold: {threshold}%)\n\n💾 <b>Top "
            "consumers:</b>\n{processes}"
        ),
        "alert_node_ram_normal": "✅ <b>Node '{name}': RAM normal.</b>\nUsage: <b>{usage}%</b>",
        "alert_node_disk_high": "⚠️ <b>Node '{name}': High Disk!</b>\nUsage: <b>{usage}%</b> (Threshold: {threshold}%)",
        "alert_node_disk_normal": "✅ <b>Node '{name}': Disk usage normal.</b>\nUsage: <b>{usage}%</b>",
        "alert_ssh_login_detected": (
            "🔔 <b>SSH Login Detected</b>\n\n👤 User: <b>{user}</b>\n🛡 Method: <b>{method}</b>\n🌍 IP: <b>{flag} "
            "{ip}</b>\n⏰ Time: <b>{time}</b>{tz}"
        ),
        "alert_f2b_ban_detected": "🛡️ <b>Fail2Ban Banned IP</b>\n\n🌍 IP: <b>{flag} {ip}</b>\n⏰ Time: <b>{time}</b>{tz}",
        "alert_cpu_high": (
            "⚠️ <b>CPU threshold exceeded!</b>\nCurrent usage: <b>{usage:.1f}%</b> (Threshold: {threshold}%)\n\n🔥 "
            "<b>Processes (% of total CPU capacity):</b>\n{processes}"
        ),
        "alert_cpu_high_repeat": (
            "‼️ <b>CPU Still HIGH!</b>\nCurrent usage: <b>{usage:.1f}%</b> (Threshold: {threshold}%)"
            "\n\n🔥 <b>Processes (% of total CPU capacity):</b>\n{processes}"
        ),
        "alert_cpu_normal": "✅ <b>CPU load normalized.</b>\nCurrent usage: <b>{usage:.1f}%</b>",
        "alert_ram_high": (
            "⚠️ <b>RAM Threshold Exceeded!</b>\nCurrent usage: <b>{usage:.1f}%</b> (Threshold: {threshold}%)\n\n💾 "
            "<b>Top consumers:</b>\n{processes}"
        ),
        "alert_ram_high_repeat": (
            "‼️ <b>RAM Still HIGH!</b>\nCurrent usage: <b>{usage:.1f}%</b> (Threshold: {threshold}%)\n\n💾 <b>Top "
            "consumers:</b>\n{processes}"
        ),
        "alert_ram_normal": "✅ <b>RAM usage normalized.</b>\nCurrent usage: <b>{usage:.1f}%</b>",
        "alert_disk_high": (
            "⚠️ <b>Disk Threshold Exceeded!</b>\nCurrent usage: <b>{usage:.1f}%</b> (Threshold: {threshold}%) "
            "{processes}"
        ),
        "alert_disk_high_repeat": (
            "‼️ <b>Disk Still HIGH!</b>\nCurrent usage: <b>{usage:.1f}%</b> (Threshold: {threshold}%) {processes}"
        ),
        "alert_disk_normal": "✅ <b>Disk usage normalized.</b>\nCurrent usage: <b>{usage:.1f}%</b>",
        "alert_no_users_for_type": "No users with notifications enabled for type '{alert_type}'.",
        "alert_sending_to_users": "Sending alert type '{alert_type}' to {count} users...",
        "alert_sent_to_users": "Alert type '{alert_type}' sent to {count} users.",
        "update_select_action": "🔄 <b>Update Center</b>\n\nWhat would you like to update?",
        "btn_update_system": "🖥 System (apt)",
        "btn_node_update_system": "🖥 Update system",
        "btn_check_bot_update": "🤖 Bot (git)",
        "btn_update_bot_now": "🚀 Update Bot",
        "btn_update_agent_and_nodes": "Update agent and nodes",
        "btn_update_agent_only": "Update agent only",
        "web_update_confirm": "Update the agent? The agent service will restart.",
        "web_node_client_update_cancel": "Choose Cancel to update the agent only.",
        "node_client_update_confirm": (
            "Update the listed node clients to the same revision as the agent? The client service on each listed "
            "node will restart.\n\n{nodes}"
        ),
        "node_client_update_plan_expired": "This confirmation has expired. Check for updates again.",
        "node_client_update_skipped": (
            "Nodes outside the update list: {count}. They are offline, already updating, or need a manual client "
            "update first."
        ),
        "node_client_update_list_above": "Nodes selected for update: {count}. The list was sent in separate messages.",
        "node_client_update_queued": (
            "Queued {count} of {total} confirmed nodes. Clients will receive the job after the updated agent starts."
        ),
        "node_client_update_pending": "Awaiting update",
        "node_client_update_current": "Already on the target revision",
        "node_client_update_updated": "Node client updated",
        "node_client_update_failed": "Node client update failed. Check the tg-node service journal for details.",
        "node_client_update_expired": "Update timed out",
        "node_client_update_superseded": "Replaced by a newer job",
        "node_client_update_no_eligible": "No online nodes support remote client updates.",
        "node_client_update_cli_prompt": "Confirm updating these nodes? [y/N] ",
        "bot_update_checking": "🔍 Checking for updates on GitHub...",
        "bot_update_up_to_date": "✅ <b>Bot is up to date.</b>\nVersion: {hash}",
        "bot_update_available": (
            "🎉 <b>Update available!</b>\n\nCurrent: <code>{local}</code>\nLatest: <code>{remote}</code>\n\n📝 "
            "<b>Changelog:</b>\n<pre>{log}</pre>"
        ),
        "bot_update_docker_warning": (
            "\n⚠️ <b>Warning (Docker):</b> In-container updates might be lost if the container is recreated. Use "
            "<code>./deploy.sh</code> on the host for a persistent update."
        ),
        "bot_update_start": "⏳ <b>Updating bot...</b>\n1. Git Pull\n2. Update dependencies\n3. Restart",
        "bot_update_success": "✅ <b>Bot updated successfully!</b>\n♻️ Restarting service...",
        "bot_update_fail": "❌ <b>Update failed:</b>\n<pre>{error}</pre>",
        "utils_vless_error": "⚠️ Error generating VLESS link: {error}",
        "utils_docker_ps_error": (
            "Failed to execute 'docker ps'. Ensure Docker is installed, running, and the bot has "
            "permissions.\n<pre>{error}</pre>"
        ),
        "watchdog_alert_prefix": "🛡️ <b>Alert System (Watchdog)</b>",
        "watchdog_log_read_error": "Log read error: {error}",
        "watchdog_log_error_found_details": "ERROR detected: {details}",
        "watchdog_log_error_found_generic": "Errors (ERROR/CRITICAL) detected in log",
        "watchdog_log_exception": "Exception reading log: {error}",
        "watchdog_status_active_ok": "🚀 <b>Bot started!</b>",
        "watchdog_status_active_error": (
            "Service <b>{bot_name}</b>: Active with errors 🟠\n\n<b>Details:</b> {details}\n\nPlease check `bot.log`."
        ),
        "watchdog_status_active_log_fail": "Service <b>{bot_name}</b>: Active 🟢 (Log check failed)",
        "watchdog_status_activating": "Service <b>{bot_name}</b>: Activating 🟡",
        "watchdog_status_restarting_bot": "Service <b>{bot_name}</b>: Service Restart 🔵",
        "watchdog_status_restarting_wd": (
            "🛡️ <b>Alert System (Watchdog)</b>\n\n🔄 <b>Service Restarting...</b>\n🤖 Tracking: <b>{bot_name}</b>"
        ),
        "watchdog_status_down": "Service <b>{bot_name}</b>: Unavailable 🔴{reason}",
        "watchdog_status_down_reason": "Reason",
        "watchdog_status_down_failed": "Status: failed",
        "watchdog_restart_fail": (
            "⚠️ Alert system FAILED to send restart command for <b>{service_name}</b>. Manual check required.\nError: "
            "{error}"
        ),
        "watchdog_systemctl_not_found": "⚠️ <code>systemctl</code> not found. Cannot check service status.",
        "watchdog_check_error": "⚠️ Error checking service status: {error}",
        "wd_downtime": "⏱️ Downtime: {value}",
        "wd_uptime": "⚡️ Uptime: {value}",
        "wd_last_backup": "📦 Last Backup: {value}",
        "wd_backup_traffic_none": "Traffic: None",
        "wd_backup_traffic_found": "Traffic ({date})",
        "wd_backup_error": "Error: {error}",
        "wd_backup_dir_not_found": "Traffic: Directory not found",
        "f2b_log_not_found": "⚠️ Fail2Ban log file not found: <code>{path}</code>",
        "f2b_log_read_error": "Could not read log file.",
        "f2b_banned": "Banned",
        "f2b_already_banned": "Already banned",
        "f2b_header": "🔒 <b>Last 10 IP bans (Fail2Ban):</b>\n\n{log_output}",
        "f2b_no_bans": "🔒 No recent IP bans found in Fail2Ban logs.",
        "f2b_read_error_generic": "⚠️ Error reading Fail2Ban log: {error}",
        "f2b_ban_entry": (
            "🔒 <b>{ban_type}</b>\n🌍 IP: <b>{flag} {ip}</b>\n⏰ Time: <b>{time}</b>{tz}\n🗓️ Date: <b>{date}</b>"
        ),
        "logs_header": "📜 <b>Recent system logs:</b>\n<pre>{log_output}</pre>",
        "logs_read_error": "⚠️ Error reading logs: {error}",
        "logs_docker_secure_not_available": (
            "⛔ Reading system logs (journalctl) is not available in Docker (Secure) mode for security reasons."
        ),
        "logs_journalctl_not_found": (
            "⚠️ Command <code>journalctl</code> not found. The 'Recent Events' module cannot work."
        ),
        "logs_journalctl_not_found_in_host": (
            "⚠️ Could not find <code>journalctl</code> on the host machine (/host/usr/bin/journalctl or "
            "/host/bin/journalctl)."
        ),
        "optimize_start": (
            "⏳ <b>Starting system optimization...</b>\n\nThis is a very long process (5-15 minutes).\nPlease do not "
            "restart the bot or run other commands."
        ),
        "optimize_success": (
            "✅ <b>Optimization completed successfully!</b>\n\n<b>Last 1000 characters of output (including "
            "sysctl):</b>\n<pre>{output}</pre>"
        ),
        "optimize_fail": (
            "❌ <b>Error during optimization!</b>\n\n<b>Return Code:</b> {code}\n<b>STDOUT (last "
            "1000):</b>\n<pre>{stdout}</pre>\n<b>STDERR (last 2000):</b>\n<pre>{stderr}</pre>"
        ),
        "optimize_menu_title": (
            "⚡️ <b>System Optimization</b>\n\nSelect modules to execute. Your choices are saved for convenience:"
        ),
        "opt_cmd_0": "📦 System update (apt)",
        "opt_cmd_1": "🧹 Cache cleanup (journal, tmp)",
        "opt_cmd_2": "🗑️ Remove Snapd",
        "opt_cmd_3": "🚀 Install Preload & ZRAM",
        "opt_cmd_4": "⚙️ Sysctl Tuning (BBR, tcp)",
        "opt_cmd_5": "🔒 SSH Tuning (UseDNS no)",
        "opt_cmd_6": "🌐 Nginx Tuning (workers)",
        "opt_cmd_7": "🔄 Systemd daemon-reexec",
        "opt_btn_exec_all": "🚀 Execute All",
        "opt_btn_exec_sel": "⚡ Optimize Selected",
        "selftest_gathering_info": "🔍 Gathering server info...",
        "selftest_error": "⚠️ Error gathering system stats: {error}",
        "selftest_inet_ok": "✅ Internet available",
        "selftest_inet_fail": "❌ No internet",
        "selftest_nodes_all_online": "✅ All nodes online ({online}/{total})",
        "selftest_nodes_some_offline": "⚠️ {online}/{total} nodes online",
        "selftest_nodes_none": "✅ Node monitoring not active",
        "selftest_target_nodes": "Nodes",
        "selftest_target_agent": "Agent",
        "selftest_ip_fail": "Could not determine",
        "selftest_ssh_source": "(from {source})",
        "selftest_ssh_source_journal": "(from journalctl)",
        "selftest_ssh_header": "\n\n📄 <b>Last SSH login{source}:</b>\n",
        "selftest_ssh_entry": (
            "👤 User: <b>{user}</b>\n🛡 Method: <b>{method}</b>\n🌍 IP: <b>{flag} {ip}</b>\n⏰ Time: <b>{time}</b>{tz}"
        ),
        "selftest_ssh_parse_fail": "Could not parse log line.",
        "selftest_ssh_not_found": "No entries found.",
        "selftest_ssh_read_error": "⏳ Error reading logs: {error}",
        "selftest_ssh_root_only": "\n\n📄 <b>Last SSH login:</b>\n<i>Info available in root mode only</i>",
        "btn_memstats_check": "🤖 Check Bot RAM usage",
        "callback_stale": "Data updated, please select the command again",
        "selftest_results_header": "🛠 <b>Server Status:</b>\n\n",
        "selftest_results_body": (
            "📊 CPU: <b>{cpu_val}</b>{cpu_bot_info}\n💾 RAM: <b>{mem_val}</b>{mem_bot_info}\n💽 Disk: "
            "<b>{disk_val}</b>{disk_bot_info}\n⏱ Uptime: <b>{uptime}</b>\n{inet_status}\n⌛ Ping ({ping_target}): "
            "<b>{ping} ms</b>\n🌐 External IP: <code>{ipv4}</code> / <code>{ipv6}</code>\n📡 Traffic ⬇ <b>{rx}</b> / ⬆ "
            "<b>{tx}</b>{reverse_ptr}"
        ),
        "selftest_reverse_ptr": "🏷 PTR Record: {ptr}",
        "selftest_bot_cpu_suffix": "used by bot",
        "selftest_bot_mem_suffix": "- bot",
        "selftest_bot_disk_suffix": "used by bot",
        "node_selftest_results_body": (
            "📊 CPU: <b>{cpu_val}</b>\n💾 RAM: <b>{mem_val}</b>\n💽 Disk: <b>{disk_val}</b>\n⏱ Uptime: "
            "<b>{uptime}</b>\n{inet_status}\n⌛ Ping ({ping_target}): <b>{ping} ms</b>\n🌐 External IP: "
            "<code>{ipv4}</code> / <code>{ipv6}</code>\n📡 Traffic ⬇ <b>{rx}</b> / ⬆ <b>{tx}</b>"
        ),
        "speedtest_start": "🚀 <b>Starting iperf3...</b>\n\nFinding the closest server. This may take 30-40 seconds.",
        "speedtest_results": (
            "🚀 <b>Speedtest Results (iperf3):</b>\n\n⬇️ <b>Download:</b> {dl:.2f} Mbps\n⬆️ <b>Upload:</b> {ul:.2f} "
            "Mbps\n⏱️ <b>Ping:</b> {ping:.2f} ms\n\n🌍 <b>Location:</b> {server}\n🏢 <b>Server:</b> {provider}"
        ),
        "speedtest_fail": "❌ Error running speedtest:\n<pre>{error}</pre>",
        "speedtest_ookla_starting": "🚀 <b>Starting Speedtest...</b>\n\nThis may take up to a minute.",
        "speedtest_ookla_results": (
            "🚀 <b>Speedtest Results:</b>\n\n⬇️ <b>Download:</b> {dl:.2f} Mbps\n⬆️ <b>Upload:</b> {ul:.2f} Mbps\n⏱️ "
            "<b>Ping:</b> {ping:.1f} ms\n\n🏢 <b>Server:</b> {server} ({location})\n🔗 <b>Details:</b> {url}"
        ),
        "speedtest_ookla_parse_error": "❌ Error processing speedtest results: invalid response format.",
        "speedtest_not_installed": (
            "❌ <b>Speedtest not installed</b>\n\nTo run the speed test, <b>{tool}</b> is required.\n\nRun the "
            "installation script:\n<code>bash &lt;(curl -Ls https://raw.githubusercontent.com/jatixs/tgbotvpscp/main/d"
            "eploy_en.sh)</code>\n\nSelect 'Update bot' to install it automatically."
        ),
        "iperf_fetch_error": "⚠️ Failed to download the iperf3 server list.",
        "iperf_fetch_error_ru": "⚠️ Failed to download the Russian iperf3 server list.",
        "iperf_parse_error_ru": "⚠️ Error parsing the Russian iperf3 server list (YAML).",
        "iperf_no_servers": "⚠️ Failed to find any available iperf3 servers.",
        "iperf_not_found": "Error: <b>iperf3</b> not found.\nInstall it via: <code>sudo apt install iperf3</code>",
        "iperf_timeout": "Error: iperf3 test timed out (server {host} is not responding).",
        "iperf_conn_error_generic": "❌ Connection error to <b>{host}</b>. Trying another server...",
        "speedtest_status_geo": "🌍 Determining servers geolocation...",
        "speedtest_status_fetch": "📥 Downloading server list...",
        "speedtest_status_fetch_ru": "📥 Downloading Russian server list...",
        "speedtest_status_ping": "⏱️ Finding the best server by ping ({count} servers)...",
        "speedtest_status_testing": "🚀 Testing speed on <b>{host}</b> ({ping} ms)...",
        "speedtest_status_downloading": "🚀 Testing speed on <b>{host}</b> ({ping} ms) ⬇️ Download...",
        "speedtest_status_uploading": "🚀 Testing speed on <b>{host}</b> ({ping} ms) ⬆️ Upload...",
        "speedtest_progress_ping": "⏱️ Finding the best server by ping... ({elapsed}s)",
        "speedtest_progress_downloading": "⬇️ Measuring download speed... ({elapsed}s)",
        "speedtest_progress_uploading": "⬆️ Measuring upload speed... ({elapsed}s)",
        "speedtest_progress_ookla": "🚀 Ookla Speedtest... ({elapsed}s)",
        "speedtest_progress_node": "⏳ Speedtest on node <b>{name}</b>... ({elapsed}s)",
        "error_message_edit_failed": "ERROR: Failed to update status message.",
        "iperf_all_attempts_failed": "❌ Speedtest failed after {attempts} attempts.",
        "sshlog_searching": "🔍 Searching for last 10 SSH events (login/fail)...",
        "sshlog_header": "🔐 <b>Last {count} SSH events{source}:</b>\n\n{log_output}",
        "sshlog_not_found": "🔐 No SSH events (login/fail) found{source}.",
        "sshlog_read_error": "⚠️ Error reading SSH log: {error}",
        "sshlog_entry_success": (
            "✅ <b>Successful login</b>\n👤 User: <b>{user}</b>\n🌍 IP: <b>{flag} {ip}</b>\n⏰ {time}{tz} ({date})"
        ),
        "sshlog_entry_invalid_user": (
            "❌ <b>Invalid user</b>\n👤 Attempt: <b>{user}</b>\n🌍 IP: <b>{flag} {ip}</b>\n⏰ {time}{tz} ({date})"
        ),
        "sshlog_entry_wrong_pass": (
            "❌ <b>Failed password</b>\n👤 User: <b>{user}</b>\n🌍 IP: <b>{flag} {ip}</b>\n⏰ {time}{tz} ({date})"
        ),
        "sshlog_entry_fail_pam": (
            "❌ <b>Failure (PAM)</b>\n👤 User: <b>{user}</b>\n🌍 IP: <b>{flag} {ip}</b>\n⏰ {time}{tz} ({date})"
        ),
        "top_header": "🔥 <b>Top processes by CPU load:</b>\n\n{output}",
        "top_fail": "❌ Error getting process list:\n<pre>{error}</pre>",
        "traffic_stop": "✅ Traffic monitoring stopped.",
        "traffic_menu_return": "🏠 Main menu:",
        "traffic_start": "📡 <b>Traffic Monitoring</b>\n\n<i>Updates every {interval} seconds.</i>",
        "traffic_start_fail": "⚠️ Failed to start traffic monitoring: {error}",
        "traffic_update_total": "📡 Total Traffic:",
        "traffic_update_speed": "⚡️ Connection Speed:",
        "traffic_rx": "⬇️ RX: {value}",
        "traffic_tx": "⬆️ TX: {value}",
        "traffic_speed_rx": "⬇️ RX: {speed:.2f} Mbps",
        "traffic_speed_tx": "⬆️ TX: {speed:.2f} Mbps",
        "btn_stop_traffic": "⏹ Stop",
        "traffic_stopped_alert": "Traffic monitoring stopped.",
        "update_start": "🔄 Server updating... This may take a few minutes.",
        "update_confirm": (
            "⚠️ <b>System Update</b>\n\nThe following command will be executed:\n<code>sudo apt update && sudo apt "
            "upgrade -y && sudo apt autoremove -y && sudo apt clean</code>\n\nContinue?"
        ),
        "btn_confirm_update": "Confirm",
        "update_success": "✅ Update complete:\n<pre>{output}</pre>",
        "update_fail": "❌ Error during update (Code: {code}):\n<pre>{error}</pre>",
        "uptime_text": "⏱ Uptime: <b>{uptime}</b>",
        "uptime_fail": "⚠️ Error getting uptime: {error}",
        "agent_uptime_report": (
            "<b>Uptime / Downtime: Main Server</b>\nCurrent server uptime: <b>{os_uptime}</b>\nLast outage: "
            "<b>{last_downtime}</b>\nLast reboot: <b>{last_reboot}</b>\nOnline: <b>{total_uptime}</b>\nTotal downtime: "
            "<b>{total_downtime}</b>\nNetwork downtime: <b>{internet_downtime}</b>\nPhysical downtime: "
            "<b>{physical_downtime}</b>"
        ),
        "node_uptime_report": (
            "<b>Uptime / Downtime: {name}</b>\nCurrent server uptime: <b>{current_uptime}</b>\nLast outage: "
            "<b>{last_downtime}</b>\nLast reboot: <b>{last_reboot}</b>\nOnline: <b>{total_uptime}</b>\nTotal downtime: "
            "<b>{total_downtime}</b>\nNetwork downtime: <b>{internet_downtime}</b>\nPhysical downtime: "
            "<b>{physical_downtime}</b>{extra}"
        ),
        "node_uptime_not_recorded": "not recorded",
        "node_uptime_status_online": "Online",
        "node_uptime_status_offline": "Offline",
        "node_uptime_status_restarting": "Restarting",
        "node_uptime_pending_reason": (
            "⏳ Current outage: <b>{current_downtime}</b>\nThe reason will be determined after the node reconnects."
        ),
        "node_uptime_rebooting_now": "🔄 Current reboot downtime: <b>{current_downtime}</b>",
        "vless_prompt_file": (
            "📤 <b>Send your Xray configuration file (JSON) OR a vless:// link</b>\n\n<i>Important: The JSON file must "
            "contain a working outbound configuration with Reality. A link will be converted to a JSON config for "
            "import.</i>"
        ),
        "vless_error_not_json": (
            "⛔ <b>Error:</b> File must be in <code>.json</code> format.\n\nPlease try sending the file again."
        ),
        "vless_prompt_name": (
            "✅ JSON file received.\n\nNow, <b>enter a name</b> for this VLESS link (e.g., 'My_Server_1'):"
        ),
        "vless_error_file_processing": "⚠️ An error occurred while processing the file: {error}",
        "vless_error_no_json_session": "⚠️ Error: JSON data not found in session. Please try again from the beginning.",
        "vless_success_caption": "✅ Your VLESS link named '<b>{name}</b>' is ready:\n\n<code>{url}</code>",
        "vless_success_json_caption": "✅ JSON configuration for '<b>{name}</b>' successfully generated!",
        "vless_menu_return": "🏠 Returning to main menu.",
        "vless_error_not_file": "⛔ Please send a <b>document</b> (file), not text.",
        "vless_error_not_text": "⛔ Please send a <b>text name</b>.",
        "xray_detecting": "🔍 Detecting installed Xray client...",
        "xray_detect_fail": "❌ Could not detect a supported Xray client (Marzban, Amnezia, 3X-UI). Update aborted.",
        "xray_detected_start_update": (
            "✅ Detected: <b>{client}</b> (container: <code>{container}</code>).\n\nUpdate Xray?"
        ),
        "xray_detected_start_update_native": "✅ Detected: <b>{client}</b>.\n\nUpdate Xray?",
        "btn_confirm_xray_update": "Confirm",
        "xray_updating": "🔄 Updating {client}... This may take a few minutes.",
        "xray_update_error": "Update process for {client} failed:\n<pre>{error}</pre>",
        "xray_update_success": "✅ Xray for <b>{client}</b> successfully updated to version <b>{version}</b>",
        "xray_error_generic": "⚠️ <b>Xray Update Error:</b>\n\n{error}",
        "xray_version_unknown": "unknown",
        "nodes_menu_header": (
            "🖥 <b>Your Server List (Nodes):</b>\n\nSelect a server to view details or manage, or use the buttons below:"
        ),
        "node_status_active": "Active 🟢",
        "node_status_offline": "Offline 🔴",
        "node_status_restarting": "Restarting 🔵",
        "node_last_seen": "Last active: {time}",
        "node_details_offline": (
            "🔴 <b>Server: {name}</b>\nStatus: <b>Offline</b>\nLast Seen: <b>{last_seen}</b>\nIP: {ip}\n\n📊 <b>Last "
            "Known Stats:</b>\nCPU: {cpu}%\nRAM: {ram}%\nDisk: {disk}%\n\n{uptime_report}"
        ),
        "node_restarting_alert": "🔵 Server '{name}' is restarting. Please wait 1-2 minutes.",
        "node_management_menu": "🟢 <b>Managing Server: {name}</b>\nIP: {ip}\nUptime: {uptime}\n\nSelect an action:",
        "node_cmd_sent": "Command '{cmd}' sent to server '{name}'.",
        "node_btn_add": "➕ Add Node",
        "node_btn_delete": "➖ Delete Node",
        "node_add_success_token": (
            "✅ <b>Node Created!</b>\n\nName: <b>{name}</b>\nToken: <code>{token}</code>\n\n<b>Installation "
            "command:</b>\n<pre><code class='language-bash'>{command}</code></pre>\n\n<i>Paste this command into your "
            "server terminal.</i>"
        ),
        "node_delete_select": "🗑 <b>Delete Node</b>\n\nSelect a server you want to delete:",
        "node_deleted": "✅ Node '{name}' successfully deleted.",
        "node_traffic_stopped_alert": "✅ Traffic monitoring for node '{name}' stopped.",
        "node_btn_rename": "✏️ Rename",
        "node_rename_prompt": "Enter new name for node <b>{name}</b>:",
        "node_rename_success": "✅ Node successfully renamed to <b>{name}</b>.",
        "node_services_loading": "⏳ Loading services...",
        "node_services_empty": "❓ <b>Services on {name}</b>\n\nNo services found on this server or node is offline.",
        "node_services_menu": "⚙️ <b>Services on {name}</b>\n\nSelect a service to manage:",
        "node_service_detail": "⚙️ <b>Service: {service}</b>\n\nStatus: {status}\nNode: {node}\n\nSelect an action:",
        "web_node_rename_success": "Name updated",
        "web_node_rename_error": "Error updating name",
        "web_billing_modal_title": "Rental Details",
        "web_billing_title": "Rental period",
        "web_searching": "Searching…",
        "web_json_parse_error": "Invalid server response. Check your connection and sign in again.",
        "web_billing_amount": "Rental cost:",
        "web_billing_date": "Next payment:",
        "web_billing_days_left": "Days left: {days}",
        "web_billing_expired": "Expired!",
        "web_billing_not_set": "Not set",
        "web_billing_bot_hint": "You can manage billing settings in the Telegram bot.",
        "web_billing_active_days": "Active ({days} days left)",
        "web_billing_status_expired": "Expired!",
        "web_billing_badge_days": "{days} days",
        "web_billing_badge_days_short": "{days} d.",
        "web_billing_status": "Status:",
        "web_billing_provider": "Provider:",
        "web_billing_provider_unknown": "Unknown",
        "web_billing_budget": "Current budget:",
        "web_billing_per_day": "~{daily}/day",
        "web_billing_per_month": "{amount}/mo",
        "web_billing_free": "Free",
        "web_billing_today": "Today",
        "web_billing_overdue_days": "Overdue by {days} d.",
        "web_billing_forecast_title": "Renewal forecast",
        "web_billing_forecast_months": "{months} mo.",
        "web_billing_forecast_until": "until {date}",
        "web_billing_period": "Paid period:",
        "web_billing_period_1": "1 month",
        "web_billing_period_3": "3 months",
        "web_billing_period_6": "6 months",
        "web_billing_period_12": "12 months (year)",
        "web_billing_period_suffix_1": "/mo",
        "web_billing_period_suffix_3": "/3 mo",
        "web_billing_period_suffix_6": "/6 mo",
        "web_billing_period_suffix_12": "/yr",
        "unit_bytes": "B",
        "unit_kb": "KB",
        "unit_mb": "MB",
        "unit_gb": "GB",
        "unit_tb": "TB",
        "unit_pb": "PB",
        "unit_kib": "KiB",
        "unit_mib": "MiB",
        "unit_gib": "GiB",
        "unit_tib": "TiB",
        "unit_pib": "PiB",
        "unit_kbps": "Kbps",
        "unit_mbps": "Mbps",
        "unit_gbps": "Gbps",
        "web_haptics_on": "Haptic feedback enabled",
        "web_haptics_off": "Haptic feedback disabled",
        "web_haptics_unsupported": "Not supported by this browser",
        "unit_year_short": "y",
        "unit_day_short": "d",
        "unit_hour_short": "h",
        "unit_minute_short": "m",
        "unit_second_short": "s",
        "start_support_message": (
            'This is an open-source project, the author is <a href="https://t.me/faridshykhaliev">@faridshykhaliev</'
            'a>. If you wish, you can support the author. This motivates the author to continue developing the '
            'project.'
        ),
        "start_support_button": " ❤️ Support the developer",
        "web_add_user_prompt": "Enter User Telegram ID:",
        "web_title": "Bot Web-agent",
        "web_dashboard_title": "Dashboard",
        "web_role_owner": "Owner",
        "web_role_admins": "Admins",
        "web_role_users": "Users",
        "web_agent_stats_title": "Network Activity",
        "web_agent_ping_label": "Ping",
        "web_agent_ping_unit": "ms",
        "web_logs_btn_bot": "Bot Logs",
        "web_logs_btn_sys": "Server Logs",
        "web_logs_btn_bot_short": "Bot",
        "web_logs_btn_sys_short": "Server",
        "web_logs_add_service": "Add service to log list",
        "web_logs_sources_title": "Service logs",
        "web_logs_tracked_services": "Tracked services",
        "web_logs_no_tracked": "No services selected yet",
        "web_logs_search_placeholder": "Search all services…",
        "web_logs_search_empty": "Nothing found",
        "web_logs_did_you_mean": "Did you mean:",
        "web_logs_no_running": "No running services. Use search to find stopped ones.",
        "web_logs_close_service": "Close service logs",
        "web_logs_select_service": "Select service",
        "web_logs_no_services": "No available services",
        "web_logs_loading_services": "Loading services…",
        "web_logs_services_error": "Unable to load services",
        "web_stats_total": "Total Nodes",
        "web_stats_active": "Active Nodes",
        "web_footer_endpoint": "Endpoint",
        "web_footer_powered": "Powered by",
        "web_traffic_total": "Total Traffic",
        "web_ips_title": "Server IP Addresses",
        "web_source_ip": "Primary IP",
        "web_additional_ips": "Additional IPs",
        "web_theme_label": "Theme",
        "web_vibration_label": "Vibration",
        "web_screenshot_mode": "Screenshot mode",
        "web_screenshot_mode_hint": "Screenshot mode — blur sensitive data",
        "web_screenshot_mode_enabled": "Screenshot mode enabled. Sensitive data is blurred.",
        "web_screenshot_mode_disabled": "Screenshot mode disabled. Sensitive data is visible.",
        "web_hidden_widgets": "Hidden Widgets",
        "web_hidden_widgets_empty": "No hidden widgets",
        "web_save_layout": "Save Layout",
        "web_widget_size": "Size",
        "web_widget_hide": "Hide",
        "web_widget_restore": "Restore",
        "web_system_logs_title": "System Logs",
        "web_add_ip": "Add IP",
        "web_no_additional_ips": "No additional IP addresses",
        "web_failed_to_load": "Failed to load IP list",
        "web_uptime": "Uptime",
        "web_server_uptime": "Server uptime",
        "web_availability": "Availability",
        "web_cpu": "CPU",
        "web_ram": "RAM",
        "web_disk": "Disk",
        "web_rx": "RX",
        "web_tx": "TX",
        "web_download": "INBOUND",
        "web_upload": "OUTBOUND",
        "web_admin_panel": "Admin Panel",
        "web_admin_desc": "Advanced network management functions available.",
        "web_logs_button": "System Logs",
        "web_settings_button": "Settings",
        "web_node_mgmt_title": "Node Management",
        "web_monitor_btn": "Monitor",
        "web_monitor_title": "Open Nodes Monitor",
        "web_node_details_title": "Node Details",
        "web_node_id_label": "ID",
        "web_copied": "Copied!",
        "web_copy_ip": "Copy IP",
        "web_resources_chart": "Resources (%)",
        "web_network_chart": "Network (KB/s)",
        "web_chart_range_title": "Chart period",
        "web_chart_range_minutes": "Minutes",
        "web_chart_range_hours": "Hours",
        "web_chart_range_days": "Days",
        "web_chart_range_live": "Live",
        "web_chart_range_no_data": "No data for this period yet",
        "web_chart_range_step": "Step",
        "web_chart_interface": "Network interface",
        "web_chart_all_interfaces": "All interfaces",
        "web_chart_interval_peak": "Measured peaks per interval",
        "web_chart_expand": "Expand",
        "web_chart_collapse": "Collapse",
        "web_logs_title": "Logs",
        "web_refresh": "Refresh",
        "web_loading": "Loading...",
        "web_logs_footer": "Last 300 lines shown",
        "web_nodes_loading": "Loading nodes data...",
        "web_no_nodes": "No nodes connected",
        "web_details_hidden": "Details hidden",
        "web_log_empty": "Log is empty",
        "web_access_denied": "Access denied",
        "web_access_denied_desc": "You do not have permission to view this page.",
        "web_logs_protected_desc": "Administrator privileges are required to view system logs.",
        "web_error": "Error: {error}",
        "web_conn_error": "Connection error: {error}",
        "web_settings_page_title": "Settings",
        "web_back": "Back",
        "web_notif_section": "Notifications Center",
        "web_notif_downtime_desc": "Notify when node goes offline",
        "web_notif_resources_desc": "CPU/RAM > 90%",
        "web_notif_logins_desc": "Successful SSH connections",
        "web_users_section": "Users",
        "web_add_user_btn": "Add",
        "web_add_node_section": "Add Node",
        "web_save_btn": "Save",
        "web_saved_btn": "Saved!",
        "web_saving_btn": "Saving...",
        "web_create_btn": "Create",
        "web_user_id": "ID",
        "web_user_name": "Name",
        "web_user_role": "Role",
        "web_user_action": "Action",
        "web_confirm_delete_user": "Delete user {id}?",
        "web_node_name_placeholder": "Server Name",
        "web_node_token": "Token (save it):",
        "web_node_cmd": "Install command:",
        "web_sys_settings_section": "System Settings",
        "web_thresholds_title": "Alert Thresholds (%)",
        "web_intervals_title": "Intervals (sec)",
        "web_logs_mgmt_title": "Log Management",
        "web_cpu_threshold": "CPU Threshold",
        "web_ram_threshold": "RAM Threshold",
        "web_disk_threshold": "Disk Threshold",
        "web_traffic_interval": "Traffic Update",
        "web_services_interval": "Services Update",
        "web_ping_interval": "Ping Update",
        "web_node_timeout": "Node Timeout (Offline)",
        "web_clear_logs_btn": "Clear Logs",
        "web_clear_logs_confirm": "Are you sure? This will delete all bot and watchdog logs.",
        "web_logs_cleared": "Logs cleared successfully.",
        "web_no_users": "No additional users",
        "error_traffic_interval_low": "Bot traffic update interval cannot be less than 5 seconds.",
        "error_traffic_interval_high": "Traffic update interval cannot be more than 100 seconds.",
        "error_services_interval_low": "Services check interval cannot be less than 2 seconds.",
        "error_ping_interval_low": "Ping check interval cannot be less than 10 seconds.",
        "web_logs_clearing": "Clearing...",
        "web_security_section": "Security",
        "web_change_password_title": "Change Web Panel Password",
        "web_current_password": "Current Password",
        "web_login_header": "<b>🔐 Web Login</b>",
        "web_login_btn": "Sign in",
        "web_reset_header": "<b>🆘 Reset Password</b>",
        "web_reset_traffic_btn": "Reset Traffic",
        "web_reset_btn": "🔐 Reset",
        "web_reset_password_title": "Reset Password",
        "web_reset_new_password": "New Password",
        "web_reset_confirm_password": "Confirm Password",
        "web_reset_save_btn": "Save Password",
        "web_reset_hint_length": "Min 8 characters",
        "web_reset_hint_number": "At least 1 digit",
        "web_password_weak": "Weak",
        "web_password_normal": "Normal",
        "web_password_strong": "Strong",
        "web_new_password": "New Password",
        "web_confirm_password": "Confirm Password",
        "web_change_btn": "Change Password",
        "web_pass_changed": "Password changed successfully!",
        "web_pass_mismatch": "Passwords do not match",
        "web_update_section": "Bot Update",
        "web_update_available_title": "Update Available!",
        "web_update_info": "Current: {local} → New: {remote}",
        "web_update_do_btn": "Update Now",
        "web_update_uptodate": "Latest version installed ({version})",
        "web_update_checking": "Checking...",
        "web_update_started": "Update started! Server is restarting, please wait...",
        "web_update_error": "Update error: {error}",
        "web_update_placeholder": "Click the button to check for updates.",
        "web_update_check_btn": "Check for Updates",
        "web_nodes_modal_title": "Node Client Updates",
        "web_nodes_modal_subtitle": "Client status on remote servers",
        "web_nodes_modal_search": "Search node by name...",
        "web_nodes_modal_all_updated": "All nodes up to date",
        "web_nodes_modal_partial_update": "{pending} of {total} require update",
        "web_nodes_modal_none_updated": "{total} require update",
        "web_nodes_all_updated_badge": "Nodes ({count})",
        "web_nodes_pending_badge": "Nodes: {count} to update",
        "web_nodes_failed_badge": "Nodes: {count} error",
        "web_nodes_badge_tooltip": "Click to view nodes list",
        "web_nodes_badge_updated": "Updated",
        "web_nodes_badge_pending": "Pending",
        "web_nodes_badge_failed": "Failed",
        "web_nodes_client_synced": "Node synchronized",
        "web_nodes_client_pending": "Update pending",
        "web_nodes_client_failed": "Client failed",
        "web_nodes_status_btn": "Node Status ({count})",
        "web_nodes_modal_total": "Total",
        "web_nodes_modal_updated": "Updated",
        "web_nodes_modal_pending": "Pending",
        "web_nodes_modal_failed": "Failed",
        "web_nodes_not_found": "No nodes found",
        "web_no_notifications": "No notifications yet",
        "web_notifications_title": "Notifications",
        "web_clear_notifications": "Clear all",
        "web_push_title": "Web Push",
        "web_push_desc": (
            "Background Push notifications for browsers and PWA (Android, iOS PWA, PC) even when the app is closed."
        ),
        "web_push_status_active": "Active",
        "web_push_status_inactive": "Disabled",
        "web_push_status_waiting": "Waiting for confirmation",
        "web_push_status_blocked": "Blocked",
        "web_push_status_unsupported": "Unsupported",
        "web_push_btn_test": "Test",
        "web_push_btn_revoke": "Revoke permissions",
        "web_push_revoke_confirm": "Revoke all Push subscriptions across all your devices?",
        "web_push_revoked_success": "All Push subscriptions have been revoked successfully!",
        "web_push_test_success": "Test push notification sent successfully!",
        "web_push_test_fail": "Failed to send test push (no active subscriptions)",
        "web_push_test_disabled_hint": "Cannot send test notification: please enable Web Push first",
        "web_push_subscribed": "Web Push notifications successfully enabled!",
        "web_push_unsubscribed": "Web Push notifications disabled",
        "web_push_permission_denied": "Notification permission was denied in browser",
        "web_push_test_title": "🔔 Test Notification",
        "web_push_test_body": "Web Push notifications for panel are configured and working!",
        "web_sessions_title": "Active Sessions",
        "web_session_current": "Current",
        "web_session_revoke": "Revoke",
        "web_logout": "Logout",
        "web_reset_uptime": "Reset Outage History",
        "web_reset_uptime_confirm": "Are you sure you want to reset outage and downtime history?",
        "web_ping_target_title": "Ping Target",
        "web_ping_target_internal": "Internal network",
        "web_ping_target_internal_short": "Internal",
        "web_ping_target_internal_desc": "Ping to your nodes",
        "web_ping_target_no_nodes": "No active nodes available for this mode",
        "web_apply": "Apply",
        "web_ip": "IP Address",
        "web_device": "Device",
        "web_last_active": "Login Time",
        "web_sessions_view_all": "View All",
        "web_sessions_revoke_all": "Revoke all other sessions",
        "web_sessions_modal_title": "Session Management",
        "web_sessions_revoked_alert": "All other sessions revoked!",
        "web_session_current_label": "Current Session",
        "web_node_delete_confirm": "Delete this node?",
        "web_search_placeholder": "Search...",
        "web_search_nothing_found": "Nothing found",
        "web_session_expired": "Session Expired",
        "web_session_expired_desc": "Your session has expired or access was revoked. Please log in again.",
        "web_please_relogin": "Please login again",
        "web_server_rebooting_desc": "Waiting to restore connection to the control panel...",
        "web_server_restored": "Connection restored!",
        "web_panel_unreachable": "Control panel unreachable",
        "web_panel_unreachable_desc": "Unable to connect to the server. Retrying...",
        "web_client_offline": "No internet connection",
        "web_client_offline_desc": "Please check your Wi-Fi or mobile network connection.",
        "web_client_online": "Internet connection restored",
        "web_slow_connection": "Slow internet connection...",
        "web_slow_connection_desc": "Server connection is slow, updates may be delayed.",
        "web_check_again": "Check now",
        "web_node_status_online": "Online",
        "web_node_last_seen": "Last seen: ",
        "web_node_traffic": "Traffic",
        "web_node_speed": "Current speed",
        "web_label_cpu": "CPU",
        "web_label_ram": "RAM",
        "web_label_disk": "DISK",
        "web_label_status": "STATUS",
        "web_label_rx": "RX",
        "web_label_ping": "Ping",
        "web_label_tx": "TX",
        "web_time_d": "d",
        "web_time_h": "h",
        "web_time_m": "m",
        "web_keyboard_title": "Bot Keyboard",
        "web_kb_desc": "Configure visibility of commands in the bot menu.",
        "web_kb_btn_config": "Configure Menu",
        "web_kb_enable_all": "Enable All",
        "web_kb_disable_all": "Disable All",
        "web_kb_modal_title": "Bot Menu Settings",
        "web_kb_active": "Active:",
        "web_kb_done": "Done",
        "web_kb_cat_monitoring": "📊 Monitoring",
        "web_kb_cat_security": "🛡️ Security & Logs",
        "web_kb_cat_management": "⚙️ Management",
        "web_kb_cat_system": "🔌 Bot Power",
        "web_kb_cat_tools": "🛠️ Tools",
        "web_kb_all_on_alert": "All buttons are already enabled!",
        "web_kb_all_off_alert": "All buttons are already disabled!",
        "web_plugins_title": "Plugins",
        "web_plugins_desc": "Choose which plugins to enable.",
        "web_plugins_btn_config": "Configure Plugins",
        "web_plugins_enable_all": "Enable All",
        "web_plugins_disable_all": "Disable All",
        "web_plugins_modal_title": "Plugin Settings",
        "web_plugins_active": "Active:",
        "web_plugins_empty": "No custom plugins found in the custom/ directory.",
        "web_plugins_all_on_alert": "All plugins are already enabled!",
        "web_plugins_all_off_alert": "All plugins are already disabled!",
        "web_plugins_none_alert": "No custom plugins found.",
        "web_logs_cleared_alert": "Cleared!",
        "web_hint_cpu_threshold": "The percentage of CPU usage above which a notification will be sent (minimum 50%).",
        "web_hint_ram_threshold": "The percentage of RAM usage above which a notification will be sent (minimum 50%).",
        "web_hint_disk_threshold": (
            "The percentage of disk usage above which a notification will be sent (minimum 50%)."
        ),
        "web_hint_traffic_interval": "Frequency of current traffic speed updates in Telegram (minimum 5 sec).",
        "web_hint_services_interval": "Frequency of service status updates in the Web Panel (minimum 2 sec).",
        "web_hint_ping_interval": "Frequency of ping checks to 8.8.8.8 (minimum 10 sec).",
        "web_hint_node_timeout": (
            "Time in seconds after which a Node (remote server) without response is considered offline and generates "
            "an alert (minimum 20 sec)."
        ),
        "web_hint_cpu_usage": "Current utilization of the Central Processing Unit.",
        "web_hint_ram_usage": "Current RAM utilization (in percentage).",
        "web_hint_disk_usage": "Current disk space usage (on the root partition '/').",
        "web_hint_uptime_bot_uptime": "Bot uptime",
        "web_hint_uptime_bot_started": "Bot started",
        "web_hint_traffic_in": "Inbound by Interface",
        "web_hint_traffic_out": "Outbound by Interface",
        "web_pass_wrong_current": "Invalid current password",
        "web_default_pass_alert": "The default password is active. Set a new password after signing in.",
        "login_forgot_pass": "Forgot password?",
        "login_reset_title": "Reset Password",
        "login_reset_desc": "Enter your Telegram ID. We will send a reset link to your private messages.",
        "login_btn_send_link": "Send Link",
        "login_btn_contact_admin": "Contact Admin",
        "login_error_user_not_found": "User not found in system.",
        "login_invalid_id": "Enter a valid Telegram ID.",
        "login_password_label": "Password",
        "login_missing_password": "Enter your password.",
        "login_invalid_credentials": "Incorrect Telegram ID or password. Try again.",
        "login_rate_limited": "Too many attempts. Try again in 5 minutes.",
        "login_telegram_only": "Password login is disabled. Sign in with Telegram.",
        "login_unavailable": "Sign-in failed. Check your connection and try again.",
        "login_link_sent_title": "Link Sent!",
        "login_link_sent_desc": "Check messages from the bot in Telegram.",
        "reset_page_title": "Set New Password",
        "reset_btn_set": "Set Password",
        "reset_success_title": "Password Changed!",
        "reset_success_desc": "You can now login with your new password.",
        "reset_token_expired": "Link expired or invalid.",
        "modal_title_alert": "Attention",
        "modal_title_confirm": "Confirmation",
        "modal_title_error": "Error",
        "modal_title_prompt": "Input Data",
        "modal_btn_ok": "OK",
        "modal_btn_cancel": "Cancel",
        "login_secure_gateway": "Secure Gateway",
        "login_insecure_gateway": "Insecure Gateway",
        "login_pass_btn": "Password Login",
        "login_back_magic": "Back to Magic Link",
        "login_or": "OR",
        "web_telegram_only_tooltip": "Telegram-only mode",
        "web_telegram_only_notice": "Only Telegram Widget login is enabled",
        "web_telegram_only_enabled": "Telegram-only mode enabled. Password login disabled.",
        "web_telegram_only_disabled": "Telegram-only mode disabled. All login methods are available.",
        "login_btn_back": "Back",
        "login_support_btn_pay": "Go to support (YooMoney)",
        "web_brand_name": core_config.TG_BOT_NAME,
        "web_fill_field": "Fill in the field",
        "web_conn_error_short": "Conn Error",
        "web_error_short": "Error",
        "web_success": "Success",
        "web_top_cpu": "Top CPU Consumers",
        "web_top_ram": "Top RAM Consumers",
        "web_top_disk": "Top I/O Usage",
        "web_uptime_since": "Since {date}",
        "web_uptime_pulse": "Each sweep marks a server update. The left peak shows CPU load and the right peak shows RAM usage.",
        "web_unit_per_sec": "/s",
        "web_log_connecting": "Connecting...",
        "web_no_sessions": "No active sessions",
        "web_error_loading_sessions": "Error loading sessions",
        "web_status_restart": "RESTARTING",
        "web_click_copy": "Click text to copy",
        "web_server_name_placeholder": "Server name",
        "web_weak_conn": "Weak internet connection...",
        "web_conn_problem": "Possible internet connection problems",
        "web_refresh_stream": "Refresh",
        "web_fatal_conn": "Internet connection problems...",
        "web_perf_mode_on": "Lite version enabled",
        "web_perf_mode_off": "Lite version disabled",
        "web_a11y_mode_on": "Visually impaired mode enabled",
        "web_a11y_mode_off": "Visually impaired mode disabled",
        "web_toggle_perf_mode": "Toggle light mode",
        "web_toggle_a11y_mode": "Toggle accessibility mode",
        "web_toggle_holiday_mode": "Holiday atmosphere (garland & snow)",
        "web_holiday_mode_on": "Holiday atmosphere enabled",
        "web_holiday_mode_off": "Holiday atmosphere disabled",
        "web_edit_ui": "Edit UI",
        "web_help_hotkeys": "Help / Hotkeys",
        "web_vnc_terminal_title": "SSH Terminal",
        "web_on": "On",
        "web_off": "Off",
        "web_server_rebooting": "Restoring session...",
        "web_reloading_page": "Reloading page...",
        "pass_strength_weak": "Weak",
        "pass_strength_fair": "Fair",
        "pass_strength_good": "Good",
        "pass_strength_strong": "Strong",
        "pass_hint_title": "Password requirements:",
        "pass_req_length": "Minimum 8 characters",
        "pass_req_num": "Minimum one number",
        "pass_req_spec": "Special char (optional)",
        "pass_match_error": "Passwords do not match",
        "pass_is_empty": "Fill in all fields",
        "web_redirecting": "Redirecting...",
        "web_logging_in": "Logging in...",
        "login_go_to_bot": "Go to Bot",
        "btn_backups": "💾 Backups",
        "btn_delete": "Delete",
        "btn_close": "Close",
        "backups_menu_title": "<b>💾 Backup Menu</b>\n\nSelect data category:",
        "btn_backup_traffic": "📶 Traffic",
        "btn_backup_config": "⚙️ Config",
        "btn_backup_logs": "📜 Logs",
        "btn_backup_nodes": "🖥 Nodes",
        "backup_in_dev": "🛠 Under development.",
        "traffic_backup_explanation": (
            "ℹ️ <b>How it works:</b>\n<i>• Backups are auto-created every {auto_interval}.\n• You can create a restore "
            "point manually.\n• Traffic restores from the latest file on reboot.</i>\n\n"
        ),
        "traffic_backup_menu_title": "<b>📶 Traffic Backup Management</b>",
        "config_backup_explanation": (
            "ℹ️ <b>How it works:</b>\n<i>• Backups are auto-created every {auto_interval}.\n• A snapshot of the config "
            "directory is saved.\n• Only 5 latest copies are kept.</i>\n\n"
        ),
        "config_backup_menu_title": "<b>⚙️ Config Backup Management</b>",
        "logs_backup_explanation": (
            "ℹ️ <b>How it works:</b>\n<i>• Backups are auto-created every {auto_interval}.\n• Logs directory is "
            "archived (excluding backup folders).\n• Only 5 latest copies are kept.</i>\n\n"
        ),
        "logs_backup_menu_title": "<b>📜 Logs Backup Management</b>",
        "nodes_backup_explanation": (
            "ℹ️ <b>How it works:</b>\n<i>• Backups are auto-created every {auto_interval}.\n• Node DB and legacy "
            "nodes.json (if present) are saved.\n• Only 5 latest copies are kept.</i>\n\n"
        ),
        "nodes_backup_menu_title": "<b>🖥 Nodes Backup Management</b>",
        "no_backups": "No backups available.",
        "btn_create_backup": "➕ Create Backup",
        "backup_created": "✅ Backup created successfully.",
        "backup_deleted": "🗑 Backup deleted.",
        "btn_backup_timer_settings": "⏱ Timer Settings",
        "btn_backup_delete_menu": "🗑 Delete Backup",
        "btn_backup_delete_all": "🧹 Delete All Backups",
        "btn_backup_interval_minus": "➖",
        "btn_backup_interval_plus": "➕",
        "btn_backup_timer_reset": "↺ Reset Timer",
        "btn_backup_toggle_on": "🟢 Enable Auto-backup",
        "btn_backup_toggle_off": "🔴 Disable Auto-backup",
        "btn_restore_backup": "Restore",
        "backup_interval_value": "⏱ {value}",
        "backup_interval_disabled": "⏱ OFF",
        "backup_interval_disabled_plain": "disabled",
        "backup_interval_status_on": "⏱ Auto-backup: every <b>{value}</b>.",
        "backup_interval_status_off": "⏱ Auto-backup: <b>disabled</b> (interval below 30 sec).",
        "backup_interval_changed": "Auto-backup interval: {value}.",
        "backup_interval_disabled_notice": "Auto-backup disabled (interval < 30 sec).",
        "backup_interval_reset_done": "Timer reset to default value: {value}.",
        "backup_toggle_enabled_toast": "Auto-backup enabled: every {value}.",
        "backup_toggle_disabled_toast": "Auto-backup disabled.",
        "backup_next_due_alert": "Next backup due in {value}.",
        "backup_delete_menu_text": "<b>🗑 Backup Deletion</b>\n\nSelect a category to delete or restore a backup file.",
        "backup_delete_all_confirm_text": (
            "⚠️ <b>Delete Confirmation</b>\n\nAre you sure you want to delete <b>all</b> backups (traffic, config, "
            "logs, nodes)?"
        ),
        "backup_delete_all_done": "Deleted backups: {count}",
        "backup_restored": "✅ Backup restored successfully.",
        "backup_restore_failed": "❌ Failed to restore backup.",
        "backup_timer_settings_text": (
            "<b>⏱ Auto-backup Timer Settings</b>\n\nCurrent value: <b>{current}</b>\n\n• Up to 10 minutes step: 30 "
            "seconds\n• After 10 minutes: + doubles, - halves\n• Below 30 seconds: auto-backup is disabled"
        ),
        "time_part_days": "{value}d",
        "time_part_hours": "{value}h",
        "time_part_minutes": "{value}m",
        "time_part_seconds": "{value}s",
        "backup_file_sent_caption": "📎 Manual '{backup_type}' backup has been created and sent.",
        "traffic_startup_alert": "🚀 <b>Bot started!</b>\n\n💾 <b>Last backup:</b> {last_backup}",
        "utils_bot_restarted": "Bot restarted successfully.",
        "utils_server_rebooted": "Server rebooted successfully.",
        "web_traffic_reset_confirm": "Are you sure you want to reset your traffic statistics to their default values??",
        "btn_reset_traffic": "🗑 Reset",
        "traffic_reset_done": "✅ Traffic statistics reset successfully.",
        "btn_refresh": "🔄 Refresh",
        "web_clear_notif_confirm": "Clear all notifications?",
        "web_notifications_cleared": "Notifications cleared.",
        "web_traffic_reset_no_emoji": "Reset",
        "modal_title_info": "Info",
        "web_logs_empty_title": "Log is empty",
        "web_logs_empty_desc": "No new entries found",
        "web_update_started_alert": "Update started! Page will reload in 15 seconds.",
        "web_seo_btn_short": "SEO",
        "web_seo_btn_long": "SEO Config",
        "web_seo_modal_title": "SEO & Branding",
        "web_seo_favicon_label": "Favicon URL (ICO/PNG)",
        "web_seo_title_label": "WebUI Title",
        "web_seo_desc_label": "Meta Description",
        "web_seo_keywords_label": "Keywords",
        "web_seo_lock_label": "Lock Configuration Forever",
        "web_seo_lock_desc": "If checked, this button will disappear forever.",
        "web_meta_lock_confirm": (
            "WARNING: You are about to lock SEO settings forever. The SEO Config button will disappear and you won't "
            "be able to change this data anymore. Continue?"
        ),
        "web_seo_btn_default": "Default",
        "web_seo_paste_help": "Paste image (Ctrl+V) supported",
        "web_image_pasted": "Image pasted from clipboard!",
        "web_meta_success": "Metadata updated successfully.",
        "web_meta_locked_alert": "Settings saved and LOCKED forever. Reloading...",
        "web_image_uploaded": "Image uploaded successfully!",
        "login_access_denied": "Access Denied",
        "login_unauthorized": (
            "User <b>@{username}</b> is not authorized.<br><br>Please ask the administrator to add your ID: <b>{id}</b>"
        ),
        "login_webapp_auth_failed": "Web App auth failed",
        "login_webapp_auth_error": "Web App Auth Error",
        "traffic_report_node": (
            "📡 <b>Traffic:</b>\n⬇️ Inbound: {rx}\n⬆️ Outbound: {tx}\n\n⚡️ <b>Speed:</b>\n⬇️ {speed_rx} Mbit/s\n⬆️ "
            "{speed_tx} Mbit/s"
        ),
        "node_response_template": "🖥 <b>Response from {name}:</b>\n\n{text}",
        "notif_menu_title": "🔔 <b>Notification Center</b>\n\nSelect a section:",
        "notif_btn_global": "🌐 Global Settings",
        "notif_btn_nodes": "🖥 Node Settings",
        "notif_global_title": "🌐 <b>Global Settings</b>\n\nThese settings apply to all nodes unless overridden.",
        "notif_nodes_list_title": "🖥 <b>Select a node to configure:</b>",
        "notif_node_settings_title": (
            "⚙️ <b>Settings for node: {name}</b>\n\nToggle notifications specifically for this server."
        ),
        "notif_override_on": "Custom settings for '{name}' saved.",
        "notif_btn_toggle_all_agent": "🤖 Toggle All Agent",
        "notif_btn_toggle_all_nodes": "🌐 Toggle All Nodes",
        "notif_all_agent_switched": "Agent Notifications: {status}",
        "notif_all_nodes_switched": "Global Node Notifications: {status}",
        "alert_ssh_login_node": (
            "🔔 <b>SSH login on node</b>\n🌐 <b>Node:</b> {node_name}\n👤 <b>User:</b> {user}\n🛡 <b>Method:</b> "
            "{method}\n🌍 <b>IP:</b> {ip_flag} {ip}\n⏰ <b>Time:</b> {node_time} ({node_tz}) / 📍 {server_time} "
            "{server_tz}"
        ),
        "alert_agent_down": (
            "🚨 <b>CRITICAL: Main agent (primary server) is UNREACHABLE!</b>\n\n🌐 <b>Reported by node:</b> "
            "{node_name}\n💭 <b>Status:</b> Agent unreachable (no heartbeat response)\n⚠️ <b>Action:</b> Check main "
            "server availability and bot service status"
        ),
        "alert_agent_recovered": (
            "✅ <b>Main agent recovered!</b>\n\n💚 <b>Status:</b> All nodes successfully connected to agent\n📡 <b>System "
            "stabilized</b>"
        ),
        "web_nodes_monitor_title": "Nodes Monitor",
        "web_nodes_monitor_mass_actions": "Mass Actions",
        "web_nodes_monitor_select_all": "Select All",
        "web_nodes_monitor_deselect_all": "Deselect All",
        "web_nodes_monitor_mass_selftest": "System Test",
        "web_nodes_monitor_mass_reboot": "Reboot",
        "web_nodes_monitor_search": "Search by name...",
        "web_nodes_monitor_filter_all": "All",
        "web_nodes_monitor_filter_online": "Online",
        "web_nodes_monitor_filter_offline": "Offline",
        "web_nodes_monitor_filter_restarting": "Restarting",
        "web_nodes_monitor_filter_btn": "Filters",
        "web_nodes_monitor_filter_title": "Filters & Sorting",
        "web_nodes_monitor_filter_status": "Status",
        "web_nodes_monitor_filter_cpu_load": "CPU Load",
        "web_nodes_monitor_filter_high": "High",
        "web_nodes_monitor_filter_medium": "Medium",
        "web_nodes_monitor_filter_low": "Low",
        "web_nodes_monitor_filter_sort_by": "Sort By",
        "web_nodes_monitor_filter_sort_name": "By Name",
        "web_nodes_monitor_filter_sort_cpu": "By CPU",
        "web_nodes_monitor_filter_sort_ram": "By RAM",
        "web_nodes_monitor_filter_sort_ping": "By Ping",
        "web_nodes_monitor_filter_sort_custom": "Custom order",
        "web_nodes_monitor_filter_reset": "Reset",
        "web_nodes_monitor_filter_apply": "Apply",
        "web_nodes_monitor_no_nodes": "No nodes to display",
        "web_nodes_monitor_no_nodes_desc": "Add a node in settings or change filters",
        "web_nodes_monitor_online": "Online",
        "web_nodes_monitor_offline": "Offline",
        "web_nodes_monitor_cpu": "CPU",
        "web_nodes_monitor_ram": "RAM",
        "web_nodes_monitor_disk": "Disk",
        "web_nodes_monitor_traffic_in": "Inbound",
        "web_nodes_monitor_traffic_out": "Outbound",
        "web_nodes_monitor_uptime": "Uptime",
        "web_avail_header": "Uptime & Outages",
        "web_uptime_history_7d": "7-day availability history",
        "web_avail_status": "Status",
        "web_avail_online": "🟢 Online",
        "web_avail_offline": "🔴 Offline",
        "web_agent_uptime_os": "Current server uptime",
        "web_agent_downtime": "Downtime",
        "web_uptime_7d_ago": "7 days ago",
        "web_uptime_today": "Today",
        "web_uptime_interval_6h": "Interval: 6h",
        "web_uptime_operational": "Operational",
        "web_uptime_internet_outage": "Network outage",
        "web_uptime_physical_outage": "Physical downtime",
        "web_uptime_no_data": "No data",
        "web_uptime_no_data_desc": "Monitoring was not yet active",
        "web_uptime_no_outages": "No outages (100%)",
        "web_uptime_net_downtime": "Network downtime",
        "web_uptime_phys_downtime": "Physical downtime",
        "web_nodes_monitor_current_uptime": "Current server uptime",
        "web_nodes_monitor_last_outage": "Last outage",
        "web_nodes_monitor_last_reboot": "Last reboot",
        "web_nodes_monitor_total_uptime": "Online",
        "web_nodes_monitor_total_downtime": "Total downtime",
        "web_nodes_monitor_internet_downtime": "Network downtime",
        "web_nodes_monitor_physical_downtime": "Physical downtime",
        "web_nodes_monitor_outage_pending": "The reason will be determined after the node reconnects",
        "web_nodes_monitor_outage_rebooting": "Current outage is caused by a reboot",
        "web_nodes_monitor_details": "Details",
        "web_nodes_monitor_detail_title": "Node Details",
        "web_nodes_monitor_tab_stats": "Statistics",
        "web_nodes_monitor_tab_services": "Services",
        "web_nodes_monitor_tab_commands": "Commands",
        "web_nodes_monitor_resources_chart": "Resources",
        "web_nodes_monitor_network_chart": "Network",
        "web_nodes_monitor_quick_actions": "Quick Actions",
        "web_nodes_monitor_btn_selftest": "Diagnostics",
        "web_nodes_monitor_btn_reboot": "Reboot Server",
        "web_nodes_monitor_btn_traffic": "Traffic",
        "web_nodes_monitor_btn_speedtest": "Speedtest",
        "web_nodes_monitor_services_loading": "Loading services...",
        "web_nodes_monitor_no_services": "No services found",
        "web_nodes_monitor_service_start": "Start",
        "web_nodes_monitor_service_stop": "Stop",
        "web_nodes_monitor_service_restart": "Restart",
        "web_nodes_monitor_confirm_reboot": "Are you sure you want to reboot this server?",
        "node_reboot_confirm": "⚠️ Reboot server <b>{name}</b>?\n\nThe server will be temporarily unavailable.",
        "node_update_confirm": "⚠️ Update system on server <b>{name}</b>?\n\nThe update may take some time.",
        "node_service_restart_confirm": (
            "⚠️ Restart service <b>{service}</b> on server <b>{name}</b>?\n\nThe service will be temporarily "
            "unavailable."
        ),
        "web_nodes_monitor_confirm_mass_reboot": "Are you sure you want to reboot selected servers?",
        "web_nodes_monitor_confirm_mass_command": "Execute {command} on {count} servers?",
        "web_nodes_monitor_confirm_service": "Execute {action} for service {name}?",
        "web_nodes_monitor_command_sent": "Command sent",
        "web_commands_sent": "Commands sent to all selected servers",
        "web_reboot_sent": "Reboot command sent",
        "web_node_modal_loading": "Loading...",
        "web_nodes_monitor_error": "An error occurred",
        "web_nodes_monitor_select_nodes": "Select at least one server",
        "web_live": "Live",
        "web_show_more": "Show more",
        "web_show_less": "Show less",
        "web_node_restarting": "Restarting",
        "web_notif_btn_global": "Global Settings",
        "web_notif_btn_nodes": "Node Settings",
        "web_notif_btn_global_subtitle": "Agent + Global Rules",
        "web_notif_btn_nodes_subtitle": "Individual Rules",
        "web_notif_global_group_agent": "Main Server (Agent)",
        "web_notif_global_group_nodes": "Remote Servers (Nodes)",
        "web_notif_source_agent": "Agent",
        "web_notif_source_node": "Node",
        "web_notif_node_label": "Node",
        "web_notif_nodes_list_title": "Select a node for individual configuration:",
        "web_notif_node_settings_title": "Individual settings override global rules for this server.",
        "web_notif_menu_desc": (
            "Here you can flexibly configure the notification system. Global rules apply to the main server and all "
            "nodes by default. If you need to override alerts for a specific node, go to individual settings."
        ),
        "web_terminal_btn": "Terminal",
        "web_terminal_title": "Web Terminal (SSH)",
        "web_terminal_ip": "IP Address:",
        "web_terminal_user": "Username:",
        "web_terminal_pass": "Password:",
        "web_terminal_connect": "Connect",
        "web_terminal_disconnect": "Disconnect",
        "web_terminal_status_disconnected": "Disconnected",
        "web_terminal_status_connecting": "Connecting...",
        "web_terminal_status_connected": "Connected",
        "web_terminal_error": "Connection error",
        "web_vnc_select_server": "Select Server",
        "web_terminal_port": "Port:",
        "web_terminal_auth_method": "Auth Method:",
        "web_terminal_password_auth": "Password",
        "web_terminal_key_auth": "SSH Key",
        "web_terminal_key": "Private Key (RSA/Ed25519):",
        "web_terminal_key_select": "Select file",
        "web_terminal_passphrase": "Key Passphrase:",
        "web_terminal_passphrase_title": "Private Key Passphrase",
        "web_terminal_passphrase_desc": "The private key is encrypted. Enter passphrase to decrypt it:",
        "web_terminal_passphrase_submit": "Decrypt & Connect",
        "web_terminal_passphrase_set": "Key passphrase set",
        "web_terminal_passphrase_clear": "Clear key passphrase",
        "web_terminal_remember": "Remember login method for this IP",
        "web_terminal_copy": "Copy",
        "web_terminal_cut": "Cut",
        "web_terminal_paste": "Paste",
        "web_hotkey_rmb": "RMB (Right click)",
        "web_hotkey_context_menu": "Context menu",
        "web_btn_got_it": "Got it",
        "web_optional": "optional",
        "web_toggle_visibility": "Show / hide",
        "web_terminal_banner": "Telegram VPS Control Panel - Web Terminal",
        "web_terminal_welcome_hint": "Enter connection details in the settings menu to continue.",
        "web_terminal_connecting_to": "Connecting to",
        "web_terminal_connection_closed": "Connection closed.",
        "web_terminal_err_ws": "WebSocket connection error",
        "web_terminal_err_ws_short": "WebSocket error.",
        "web_terminal_err_invalid_ip": "Please enter a valid IP",
        "web_terminal_err_invalid_user": "Please enter a username",
        "web_terminal_err_missing_host_user": "Missing host or username",
        "web_terminal_err_access_denied": "Access denied: Unknown host",
        "web_terminal_err_invalid_key": "Invalid SSH Key",
        "web_terminal_err_bcrypt_required": (
            "The bcrypt package is required to decrypt OpenSSH keys with KDF. Install it: pip install bcrypt"
        ),
        "web_terminal_err_passphrase_required": "Passphrase is required or invalid passphrase provided",
        "web_terminal_passphrase_placeholder": "Passphrase",
        "web_terminal_unit_hour": "h",
        "web_terminal_unit_min": "m",
        "web_ping_error_title": "Error: ping unavailable",
        "web_ping_error_desc": "The system could not measure network latency using primary or fallback methods.",
        "web_ping_how_to_fix_btn": "How to fix?",
        "web_ping_fix_tcp": (
            "<b>TCP</b> mode is selected.<br><br>1. Ensure your provider's firewall does not block outbound traffic "
            "to port <b>53</b>.<br>2. Make sure the <code>ping</code> utility is installed (the system tried an ICMP "
            "fallback, but it also failed)."
        ),
        "web_ping_fix_http": (
            "<b>HTTP</b> mode is selected.<br><br>1. Ensure the server has internet access (port <b>443</b>).<br>2. "
            "Make sure the <code>ping</code> utility is installed (the system tried an ICMP fallback, but it also "
            "failed)."
        ),
        "billing_setup": "Setup billing",
        "billing_change_amount": "Change amount",
        "billing_change_currency": "Change currency",
        "billing_currency_eur": "Euro (€)",
        "billing_currency_usd": "Dollar ($)",
        "billing_currency_rub": "Ruble (₽)",
        "billing_currency_success": "Currency changed to {currency}!",
        "billing_shift_date": "Shift payment date",
        "billing_prompt_amount": "Enter the new billing amount:",
        "billing_prompt_date_shift": "How many days to shift the payment date? (Enter a number)",
        "billing_notification": (
            "⚠️ Payment reminder! Server: {node_name} ({provider}). To pay: {amount} {currency} by {date}."
        ),
        "btn_billing": "💳 Billing",
        "billing_toggle_reminder": "Payment Reminder",
        "billing_payment_reminder": "⚠️ <b>Payment reminder</b>\nServer: {name}\nAmount: {amount}\nDue date: {date}",
        "billing_date_not_set": "Not set",
        "billing_invalid_amount": "Enter a valid number for the amount.",
        "billing_invalid_date": "Enter a number of days or a valid date (DD.MM.YYYY).",
        "billing_free": "Free",
        "billing_date_past_error": "Date cannot be in the past. Please enter a date starting from today.",
        "billing_menu_text": "💳 <b>{name}</b>\n\n💰 <b>Amount due:</b> {amount}\n📅 <b>Next payment:</b> {date}",
        "billing_menu_text_node": (
            "💳 <b>{name}</b>\n🏢 <b>Provider:</b> {provider}\n\n💰 <b>Amount due:</b> {amount}\n📅 <b>Next payment:</b> "
            "{date}"
        ),
        "billing_forecast_btn": "📊 Forecast",
        "billing_change_period": "Change period",
        "billing_select_period_prompt": "Select the paid billing period:",
        "billing_period_1": "1 month",
        "billing_period_3": "3 months",
        "billing_period_6": "6 months",
        "billing_period_12": "12 months (year)",
        "billing_period_suffix_1": "/mo",
        "billing_period_suffix_3": "/3 mo",
        "billing_period_suffix_6": "/6 mo",
        "billing_period_suffix_12": "/yr",
        "billing_period_success": "Billing period updated!",
        "billing_provider_unknown": "Unknown",
        "billing_line_provider": "🏢 <b>Provider:</b> {provider}",
        "billing_line_amount": "💰 <b>Amount due:</b> {amount}",
        "billing_line_date": "📅 <b>Next payment:</b> {date}",
        "billing_line_budget": "💵 <b>Current budget:</b> {budget} (~{daily}/day)",
        "billing_days_remaining": "{days} days left",
        "billing_days_today": "today",
        "billing_days_overdue": "overdue: {days} d.",
        "billing_forecast_no_amount": "Billing amount is not set. Set an amount to calculate the forecast.",
        "billing_forecast_free": "This server is free (0 per month). No renewal payment forecast needed.",
        "billing_forecast_popup_header": "📊 Renewal forecast\nRate: {amount} (~{daily}/day)",
        "billing_forecast_popup_row_dated": "{months} mo: {amount} → {date}",
        "billing_forecast_popup_row": "{months} mo: {amount}",
        "menu_button_expired": "⌛ This button has expired. Please reopen the menu via /menu.",
        "billing_menu_header": "💳 <b>Server Billing</b>\nSelect a server to manage payments:",
        "master_server_name": "My Server (Agent)",
        "alert_agent_name": "Main server",
        "alert_agent_network_issue": "🟠 Network issues",
        "alert_node_status_restarting": "🔄 Restarting",
        "alert_node_status_offline": "🔴 Offline",
        "alert_node_status_online": "🟢 Online",
        "alert_nodes_back": "✅ <b>Back online:</b> {names}",
        "alert_nodes_unavailable": "⚠️ <b>Temporarily unavailable:</b> {names}",
        "alert_nodes_summary": "<b>Current Server Status:</b>",
        "alert_node_broadcast_down": (
            "⚠️ <b>Attention, technical issues!</b>\nNode <b>{node_name}</b> is temporarily unavailable.\n\n<b>Current "
            "Server Status:</b>\n{list}"
        ),
        "alert_node_broadcast_up": (
            "✅ <b>Great news!</b>\nNode <b>{node_name}</b> is back online and operating normally!\n\n<b>Current Server "
            "Status:</b>\n{list}"
        ),
        "alert_btn_settings": "⚙️ Settings",
        "alert_welcome_new": (
            "👋 Welcome!\n\nYou are now subscribed to admin notifications.\n⚠️ <b>Attention:</b> You can only write to "
            "this bot <b>in reply</b> to messages from the admin (use Telegram's «Reply» feature).\nThe bot does not "
            "accept regular messages."
        ),
        "alert_welcome_existing": (
            "✅ You are already subscribed to notifications.\n⚠️ Reminder: to write to us, use the «Reply» function on "
            "any message from the admin."
        ),
        "alert_settings_text": (
            "⚙️ <b>Notification Settings</b>\n\nHere you can choose which servers to receive automated system "
            "notifications from."
        ),
        "alert_reply_error_not_reply": (
            "⚠️ Error: please use the <b>«Reply»</b> function on a message from the admin so we can receive your "
            "response."
        ),
        "alert_reply_error_self": (
            "⚠️ Error: You replied to your own message. Please reply to a message from the admin."
        ),
        "alert_reply_error_bot": (
            "⚠️ Error: You replied to a system bot message. Please reply to a message from the admin."
        ),
        "alert_flood_wait": "⏳ Please wait a few seconds before sending the next message.",
        "alert_msg_sent": "✅ Message sent.",
        "alert_btn_notifications_disabled": "🔕 Notifications: Disabled",
        "alert_btn_notifications_enabled": "🔔 Notifications: Enabled",
        "alert_btn_mute_all_on": "🔕 All messages: Muted",
        "alert_btn_mute_all_off": "🔔 All messages: Active",
        "alert_btn_broadcasts_on": "🔔 Broadcasts: Enabled",
        "alert_btn_broadcasts_off": "🔕 Broadcasts: Disabled",
        "alert_mute_all_warning": (
            "🤫 <b>Activating Total Radio Silence?</b>\n\nAre you sure you want to mute <b>all</b> messages?\n\nNot "
            "only announcements, but also <b>real server down alerts and critical incident notifications</b> will no "
            "longer be delivered to this chat! The datacenter could be on fire while you sleep peacefully, "
            "completely unaware.\n\nMute everything?"
        ),
        "alert_btn_confirm_mute": "✅ OK",
        "alert_btn_cancel_mute": "❌ Cancel",
        "alert_mute_all_confirmed": "🔕 All messages muted. Peace and quiet!",
        "alert_mute_all_cancelled": "🔔 Mute cancelled.",
        "alert_unmuted_all_notify": "🔔 Notifications active!",
        "alert_broadcast_err_unsupported": (
            "⚠️ <b>This message type is not supported for broadcasting.</b>\n\nPlease use standard text or media "
            "(photo, video, document, audio, voice, video note, sticker, animation, or poll)."
        ),
        "alert_reaction_notify": (
            "❤️ <b>Reaction to message</b>\n👤 <b>{user_name}</b> ({username_str})\n🆔 ID: "
            "<code>{user_id}</code>\n━━━━━━━━━━━━━━━━━━━━━━━━\nReaction: <b>{reaction}</b>"
        ),
        "alert_reaction_removed": (
            "💔 <b>Reaction removed</b>\n👤 <b>{user_name}</b> ({username_str})\n🆔 ID: "
            "<code>{user_id}</code>\n━━━━━━━━━━━━━━━━━━━━━━━━\nWas: {old_reaction}"
        ),
        "alert_poll_answer_notify": (
            "📊 <b>Poll answer</b>\n👤 <b>{user_name}</b> ({username_str})\n🆔 ID: "
            "<code>{user_id}</code>\n━━━━━━━━━━━━━━━━━━━━━━━━\n<b>Poll:</b> {question}\n<b>Selection:</b> "
            "<b>{options}</b>"
        ),
        "alert_poll_answer_retracted": (
            "📊 <b>Poll vote retracted</b>\n👤 <b>{user_name}</b> ({username_str})\n🆔 ID: "
            "<code>{user_id}</code>\n━━━━━━━━━━━━━━━━━━━━━━━━\n<b>Poll:</b> {question}\n<i>Client retracted their "
            "vote.</i>"
        ),
        "alert_poll_results_header": "📊 <b>Poll Results:</b>\n<i>\"{question}\"</i>\n",
        "alert_poll_total_voters": "👥 Total votes: <b>{total}</b>",
        "alert_reactions_header": "❤️ <b>Subscribers Reactions:</b>\n",
        "alert_reactions_total": "✨ Total reactions: <b>{total}</b>",
        "alert_btn_refresh": "🔄 Refresh",
        "node_btn_alert_bot": "Alert Bot",
        "alert_admin_title": "📣 <b>Alert Module — Control Panel</b>",
        "alert_admin_subscribers_count": "👥 Subscribers: <b>{count}</b>",
        "alert_admin_bot_status": "🤖 Alert Bot: <b>{status}</b>",
        "alert_status_active": "active",
        "alert_status_inactive": "inactive",
        "alert_admin_choose_action": "Choose an action:",
        "alert_btn_broadcast": "📣 Broadcast",
        "alert_btn_subscribers": "👥 Subscribers {label}",
        "alert_label_count": "({count} users)",
        "alert_label_empty": "(empty)",
        "alert_btn_delete_broadcast": "🗑 Delete broadcast {label}",
        "alert_btn_reply": "💬 Reply",
        "alert_btn_back_to_panel": "🔙 Back to panel",
        "alert_btn_confirm_del_all": "🗑 Yes, delete for all",
        "alert_btn_back_to_list": "🔙 Back to list",
        "alert_btn_revoke_all": "🗑 Revoke (delete for all)",
        "alert_btn_pin_on": "📌 Pin: YES",
        "alert_btn_pin_off": "📌 Pin: NO",
        "alert_btn_sound_on": "🔔 With sound",
        "alert_btn_sound_off": "🔕 Silent",
        "alert_btn_add_button": "🔘 Add button",
        "alert_btn_button_info": "🔘 Button: {info}…",
        "alert_btn_send_all": "✅ Send to all",
        "alert_btn_edit": "✏️ Edit",
        "alert_broadcast_params_title": (
            "⚠️ <b>Broadcast Parameters</b>\n\n👥 Recipients: <b>{count}</b>\n📌 Pin for all: "
            "<b>{pin}</b>\n{sound}\n{button}\n\nAdjust options below and click <b>Send to all</b>:"
        ),
        "alert_sound_line_silent": "\n🔕 Delivery: <b>Silent</b>",
        "alert_sound_line_loud": "\n🔔 Delivery: <b>With sound</b>",
        "alert_button_line_set": "\n🔘 Button: <b>{title}</b> (<code>{url}</code>)",
        "alert_button_line_unset": "\n🔘 Button: <i>not set</i>",
        "alert_yes": "Yes",
        "alert_no": "No",
        "alert_admin_access_denied": "⛔ Access denied",
        "alert_admin_no_subscribers": "📭 No subscribers to broadcast to.",
        "alert_broadcast_prompt": (
            "📣 <b>Broadcast</b>\n\nSubscribers: <b>{count}</b>\n\nSend message to broadcast (text, photo, video, etc.):"
        ),
        "alert_subscribers_title": (
            "📣 <b>Alert Module — Subscribers</b>\n\n👥 Total: <b>{total}</b>\n📄 Page {page} of {total_pages}\n\n{list}\n"
        ),
        "alert_subscribers_empty": (
            "📣 <b>Alert Module — Control Panel</b>\n\n📭 No subscribers yet.\n\nChoose an action:"
        ),
        "alert_button_setup_prompt": (
            "🔘 <b>Configure Broadcast Button</b>\n\nSend button title and link separated by "
            "<code>|</code>:\n<code>Example: Our Channel | https://t.me/telegram</code>\n\nOr send <code>-</code> "
            "(hyphen) to remove button."
        ),
        "alert_button_err_invalid_url": (
            "⚠️ Invalid link! The link must start with <code>http://</code>, <code>https://</code> or "
            "<code>tg://</code>"
        ),
        "alert_button_err_format": "⚠️ Format: <code>Button title | https://link</code> or <code>-</code> to remove.",
        "alert_bot_not_active": "⚠️ Alert Bot is inactive.",
        "alert_broadcast_starting": "📤 Broadcast started...",
        "alert_broadcast_progress": "⏳ <b>Broadcast in progress...</b>\nPlease wait.",
        "alert_broadcast_finished": (
            "✅ <b>Broadcast Finished</b>\n\n📤 Successful: <b>{sent_ok}</b>\n❌ Failed: <b>{sent_fail}</b>\n\nChoose an "
            "action:"
        ),
        "alert_history_empty": "📭 Broadcast history is empty (no active messages).",
        "alert_history_title": (
            "🗑 <b>Delete Messages for Clients</b>\n\nSelect a broadcast to delete from private messages for all "
            "subscribers:\n"
        ),
        "alert_broadcast_not_found": "⚠️ Broadcast not found or already deleted.",
        "alert_delete_confirm_prompt": (
            "🗑 <b>Delete Broadcast for Clients</b>\n\n📅 Date: <b>{date}</b>\n💬 Text/media: <i>{preview}</i>\n👥 "
            "Recipients: <b>{recipients}</b>{extra}\n\n⚠️ This message will be permanently deleted for all "
            "{recipients} subscribers. Proceed?"
        ),
        "alert_deleting_progress_notice": "⏳ Deleting the broadcast for all subscribers…",
        "alert_broadcast_err_unsupported_notice": "⚠️ This message type is not supported for broadcasts.",
        "alert_deleting_progress": "⏳ <b>Deleting messages for all subscribers...</b>\nPlease wait.",
        "alert_delete_result": (
            "<b>Broadcast deletion results</b>\n\n🗑 Deleted messages: <b>{del_ok}</b>\n"
            "⚠️ Failed to delete: <b>{del_fail}</b>\n\nChoose an action:"
        ),
        "alert_reply_prompt": (
            "✏️ <b>Reply to client</b> <code>{user_id}</code>\n\nSend your reply (text, photo, voice, etc.):"
        ),
        "alert_reply_client_not_found": "⚠️ Error: Client ID not found.",
        "alert_reply_bot_inactive": "⚠️ Alert Bot is inactive — cannot reply.",
        "alert_reply_success": "✅ <b>Reply sent</b> to client <code>{user_id}</code>.",
        "alert_reply_fail": "❌ Send error <code>{user_id}</code>: {error}",
        "alert_ticket_header": (
            "📨 <b>Client replied to notification</b>\n👤 <b>{user_name}</b> ({username_str})\n🆔 ID: "
            "<code>{user_id}</code>\n━━━━━━━━━━━━━━━━━━━━━━━━\n"
        ),
        "alert_fsm_button_cancelled": "Button setup cancelled.",
        "alert_fsm_cancelled": "Cancelled.",
        "alert_user_info_not_admin": (
            "📣 <b>Alert Bot</b>\n\nThis section is intended for sending tickets to administrator.\nYou can send your "
            "messages directly to our bot."
        ),
        "alert_btn_client_lang": "🌐 Language: 🇬🇧 English",
        "btn_page_prev": "⬅️",
        "btn_page_next": "➡️",
        "node_page_prev": "⬅️ Back to Monitoring",
        "node_page_next": "➡️ Settings & Management",
    },
}


def load_user_settings():
    try:
        settings = get_bot_config_sync("user_settings", {})
        if settings:
            loaded_data_int_keys = {int(k): v for k, v in settings.items()}
            shared_state.USER_SETTINGS.clear()
            shared_state.USER_SETTINGS.update(loaded_data_int_keys)
            logging.info(log_text("user_settings_loaded"))
        else:
            shared_state.USER_SETTINGS.clear()
            logging.info("User settings (languages) not found or empty.")
    except Exception as e:
        safe_e = str(e).replace("\n", " ").replace("\r", "")
        logging.error(f"Error loading user_settings: {safe_e}")
        shared_state.USER_SETTINGS.clear()


def save_user_settings():
    try:
        settings_to_save = {str(k): v for k, v in shared_state.USER_SETTINGS.items()}
        set_bot_config_sync("user_settings", settings_to_save)
        logging.debug("User settings (languages) saved.")
    except Exception as e:
        safe_e = str(e).replace("\n", " ").replace("\r", "")
        logging.error(f"Error saving user_settings: {safe_e}")


async def load_user_settings_async():
    try:
        settings = await core_config.get_bot_config("user_settings", {})
        if settings:
            loaded_data_int_keys = {int(k): v for k, v in settings.items()}
            shared_state.USER_SETTINGS.clear()
            shared_state.USER_SETTINGS.update(loaded_data_int_keys)
            logging.info(log_text("user_settings_loaded"))
        else:
            shared_state.USER_SETTINGS.clear()
            logging.info("User settings (languages) not found or empty.")
    except Exception as e:
        safe_e = str(e).replace("\n", " ").replace("\r", "")
        logging.error(f"Error loading user_settings: {safe_e}")
        shared_state.USER_SETTINGS.clear()


async def save_user_settings_async():
    try:
        settings_to_save = {str(k): v for k, v in shared_state.USER_SETTINGS.items()}
        await core_config.set_bot_config("user_settings", settings_to_save)
        logging.debug("User settings (languages) saved.")
    except Exception as e:
        safe_e = str(e).replace("\n", " ").replace("\r", "")
        logging.error(f"Error saving user_settings: {safe_e}")


def get_user_lang(user_id: int | str | None) -> str:
    if isinstance(user_id, int):
        return shared_state.USER_SETTINGS.get(user_id, {}).get(
            "lang", core_config.DEFAULT_LANGUAGE
        )
    elif isinstance(user_id, str):
        if user_id in STRINGS:
            return user_id
        else:
            return core_config.DEFAULT_LANGUAGE
    else:
        if user_id is not None:
            logging.warning(
                f"get_user_lang called with unexpected user_id type: {type(user_id)}. Returning default language."
            )
        return core_config.DEFAULT_LANGUAGE


def set_user_lang(user_id: int | str | None, lang: str):
    if user_id is None:
        logging.warning("set_user_lang called with user_id=None. Save cancelled.")
        return
    if not isinstance(user_id, int):
        try:
            user_id = int(user_id)
        except (ValueError, TypeError):
            logging.error(
                f"set_user_lang called with non-numeric user_id: {user_id}. Save cancelled."
            )
            return
    if user_id not in shared_state.USER_SETTINGS:
        shared_state.USER_SETTINGS[user_id] = {}
    shared_state.USER_SETTINGS[user_id]["lang"] = lang
    save_user_settings()
    logging.info(f"Language for user {user_id} changed to '{lang}' and saved.")


async def set_user_lang_async(user_id: int | str | None, lang: str):
    if user_id is None:
        logging.warning("set_user_lang_async called with user_id=None. Save cancelled.")
        return
    if not isinstance(user_id, int):
        try:
            user_id = int(user_id)
        except (ValueError, TypeError):
            logging.error(
                f"set_user_lang_async called with non-numeric user_id: {user_id}. Save cancelled."
            )
            return
    if user_id not in shared_state.USER_SETTINGS:
        shared_state.USER_SETTINGS[user_id] = {}
    shared_state.USER_SETTINGS[user_id]["lang"] = lang
    await save_user_settings_async()
    logging.info(f"Language for user {user_id} changed to '{lang}' and saved.")


def get_text(key: str, user_id_or_lang: int | str | None, **kwargs) -> str:
    lang = core_config.DEFAULT_LANGUAGE
    if isinstance(user_id_or_lang, int):
        lang = get_user_lang(user_id_or_lang)
    elif isinstance(user_id_or_lang, str) and user_id_or_lang in STRINGS:
        lang = user_id_or_lang
    string_template = STRINGS.get(lang, {}).get(
        key, STRINGS.get(core_config.DEFAULT_LANGUAGE, {}).get(key, f"[{key}]")
    )
    try:
        if kwargs:
            return string_template.format(**kwargs)
        else:
            return string_template
    except (KeyError, TypeError, ValueError) as e:
        safe_key = key.replace("\n", "").replace("\r", "")
        safe_lang = lang.replace("\n", "").replace("\r", "")
        safe_e = str(e).replace("\n", " ").replace("\r", "")
        logging.warning(
            f"Formatting error for key '{safe_key}' language '{safe_lang}'. Error: {safe_e}"
        )
        return string_template


_ = get_text


@cache
def get_all_translations(key: str) -> list[str]:
    translations = []
    for lang_code, lang_strings in STRINGS.items():
        if key in lang_strings:
            translations.append(lang_strings[key])
    unique_translations = list(set(translations))
    if not unique_translations:
        safe_key = key.replace("\n", "").replace("\r", "")
        logging.error(f"Translation key '{safe_key}' not found in any language!")
        return [f"[{key}]"]
    return unique_translations


def I18nFilter(key: str):
    return F.text.in_(get_all_translations(key))


def get_language_keyboard() -> InlineKeyboardMarkup:
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🇷🇺 Русский", callback_data="set_lang_ru"),
                InlineKeyboardButton(text="🇬🇧 English", callback_data="set_lang_en"),
            ]
        ]
    )
    return keyboard


# ─── Localized server logs ──────────────────────────────────────────────────
# Frequent/key journalctl log lines, shown in the language chosen by the main admin.

LOG_STRINGS = {
    "en": {
        "logging_initialized": "Logging initialized. Mode: {mode}. Sensitive data redaction: {redaction}",
        "bot_starting_mode": "Bot starting in mode: {mode}",
        "orm_initialized": "ORM initialized. DB: {db}",
        "users_loaded": "Users loaded: {count}",
        "alerts_config_loaded": "Alerts config loaded from bot.db.",
        "services_config_loaded": "Services config loaded from bot.db: {count} services.",
        "critical_service_readded": "Re-added critical service: {name}",
        "user_settings_loaded": "User settings (languages) loaded from bot.db.",
        "agent_availability_loaded": "Agent availability loaded from bot.db.",
        "orchestrator_setup_start": "🧠 Memory Orchestrator: Setting up...",
        "orchestrator_module_always_on": "  ✅ {module} (always-on) loaded.",
        "orchestrator_module_on_demand": (
            "  ⏸️  {module} (on-demand) — {msg} msg + {cb} cb handlers registered as proxies."
        ),
        "orchestrator_setup_complete": "🧠 Memory Orchestrator: Setup complete. {loaded}/{total} modules loaded.",
        "orchestrator_gc_started": "🧠 Memory Orchestrator GC loop started.",
        "web_server_starting": "Starting Agent Web Server...",
        "web_routes_registered": "Web route tables registered successfully",
        "background_tasks_started": "Background tasks started: {tasks}",
        "nodes_monitor_started": "Nodes Monitor started.",
        "web_server_started": "Web server started on {host}:{port}",
        "polling_starting": "Starting polling...",
        "client_alerts_polling_start": "[client_alerts] Starting Alert Bot polling...",
        "translate_google_error": (
            "Google Translate error (status {status}). Attempting translation via MyMemory API..."
        ),
        "translate_mymemory_error": "MyMemory API error (status {status})",
        "translate_error": "Translation API error: {error}",
    },
    "ru": {
        "logging_initialized": (
            "Логирование инициализировано. Режим: {mode}. Скрытие чувствительных данных: {redaction}"
        ),
        "bot_starting_mode": "Бот запускается в режиме: {mode}",
        "orm_initialized": "ORM инициализирован. БД: {db}",
        "users_loaded": "Пользователи загружены: {count}",
        "alerts_config_loaded": "Конфигурация оповещений загружена из bot.db.",
        "services_config_loaded": "Конфигурация служб загружена из bot.db: {count} шт.",
        "critical_service_readded": "Критическая служба возвращена: {name}",
        "user_settings_loaded": "Настройки пользователей (языки) загружены из bot.db.",
        "agent_availability_loaded": "Доступность агента загружена из bot.db.",
        "orchestrator_setup_start": "🧠 Memory Orchestrator: настройка...",
        "orchestrator_module_always_on": "  ✅ {module} (постоянный) загружен.",
        "orchestrator_module_on_demand": (
            "  ⏸️  {module} (по требованию) — {msg} msg + {cb} cb обработчиков зарегистрировано как прокси."
        ),
        "orchestrator_setup_complete": (
            "🧠 Memory Orchestrator: настройка завершена. {loaded}/{total} модулей загружено."
        ),
        "orchestrator_gc_started": "🧠 Memory Orchestrator: цикл сборки мусора запущен.",
        "web_server_starting": "Запуск веб-сервера агента...",
        "web_routes_registered": "Таблицы веб-маршрутов успешно зарегистрированы",
        "background_tasks_started": "Фоновые задачи запущены: {tasks}",
        "nodes_monitor_started": "Монитор нод запущен.",
        "web_server_started": "Веб-сервер запущен на {host}:{port}",
        "polling_starting": "Запуск поллинга...",
        "client_alerts_polling_start": "[client_alerts] Запуск поллинга Alert Bot...",
        "translate_google_error": (
            "Ошибка перевода через Google Translate (статус {status}). Попытка перевода через MyMemory API..."
        ),
        "translate_mymemory_error": "Ошибка MyMemory API (статус {status})",
        "translate_error": "Общая ошибка API перевода: {error}",
    },
}


def get_log_language() -> str:
    """Language used for server/journalctl logs: the main admin's chosen language."""
    try:
        return get_user_lang(core_config.ADMIN_USER_ID)
    except Exception:
        return core_config.DEFAULT_LANGUAGE


def log_text(key: str, **kwargs) -> str:
    """Resolves a key from LOG_STRINGS into the main admin's language, for use in logging calls."""
    lang = get_log_language()
    template = LOG_STRINGS.get(lang, {}).get(key) or LOG_STRINGS.get("en", {}).get(key, f"[{key}]")
    try:
        return template.format(**kwargs) if kwargs else template
    except Exception:
        return template
