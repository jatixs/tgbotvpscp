import os

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from .config import ADMIN_USER_ID, INSTALL_MODE, KEYBOARD_CONFIG
from .i18n import _, get_user_lang
from .plugins import PLUGIN_CATEGORIES, discover_custom_plugins, get_plugin_display_title
from .shared_state import ALERTS_CONFIG, ALLOWED_USERS, USER_NAMES

BTN_CONFIG_MAP = {
    "btn_selftest": "enable_selftest",
    "btn_traffic": "enable_traffic",
    "btn_uptime": "enable_uptime",
    "btn_speedtest": "enable_speedtest",
    "btn_top": "enable_top",
    "btn_xray": "enable_xray",
    "btn_sshlog": "enable_sshlog",
    "btn_fail2ban": "enable_fail2ban",
    "btn_logs": "enable_logs",
    "btn_users": "enable_users",
    "btn_vless": "enable_vless",
    "btn_update": "enable_update",
    "btn_optimize": "enable_optimize",
    "btn_restart": "enable_restart",
    "btn_reboot": "enable_reboot",
    "btn_notifications": "enable_notifications",
    "btn_nodes": "enable_nodes",
    "btn_services": "enable_services",
    "btn_billing": "enable_billing",
}

# Buttons that require Admin or Root role
ADMIN_ONLY_BTNS = [
    "btn_users",
    "btn_speedtest",
    "btn_top",
    "btn_xray",
    "btn_vless",
    "btn_nodes",
    "btn_billing",
    "btn_configure_plugins",
]
# Buttons that require Root role AND root install mode
ROOT_ONLY_BTNS = [
    "btn_sshlog",
    "btn_fail2ban",
    "btn_logs",
    "btn_update",
    "btn_restart",
    "btn_reboot",
    "btn_optimize",
]
# Categories whose buttons can be toggled in settings (excludes cat_settings)
CONFIGURABLE_CATEGORIES = ["cat_monitoring", "cat_management", "cat_security", "cat_tools"]
CATEGORY_MAP = {
    "cat_monitoring": [
        "btn_selftest",
        "btn_traffic",
        "btn_uptime",
        "btn_speedtest",
        "btn_top",
    ],
    "cat_management": [
        "btn_nodes",
        "btn_users",
        "btn_services",
        "btn_update",
        "btn_optimize",
        "btn_restart",
        "btn_reboot",
        "btn_billing",
    ],
    "cat_security": ["btn_sshlog", "btn_fail2ban", "btn_logs"],
    "cat_tools": ["btn_xray", "btn_vless", "btn_notifications", "btn_client_alerts"],
    "cat_settings": ["btn_language", "btn_configure_menu", "btn_configure_plugins", "btn_backups"],
}


def _is_user_admin(user_id: int) -> bool:
    """Return True if user_id has admin or root role."""
    return user_id == ADMIN_USER_ID or (
        ALLOWED_USERS.get(user_id, {}).get("group") == "admins"
        if isinstance(ALLOWED_USERS.get(user_id), dict)
        else ALLOWED_USERS.get(user_id) == "admins"
    )


OWNER_BUTTONS = {"btn_update", "btn_restart", "btn_reboot", "btn_optimize", "btn_backups",
                 "btn_xray", "btn_configure_plugins", "btn_client_alerts"}


def _category_has_visible_buttons(category_key: str, user_id: int) -> bool:
    """Return True if at least one button in the category is visible to this user."""
    is_admin = _is_user_admin(user_id)
    is_root_mode = INSTALL_MODE == "root"
    for btn_key in CATEGORY_MAP.get(category_key, []):
        if btn_key in OWNER_BUTTONS and user_id != ADMIN_USER_ID:
            continue
        config_key = BTN_CONFIG_MAP.get(btn_key)
        if config_key and not KEYBOARD_CONFIG.get(config_key, True):
            continue
        if btn_key in ADMIN_ONLY_BTNS and not is_admin:
            continue
        if btn_key in ROOT_ONLY_BTNS and not (is_root_mode and is_admin):
            continue
        # btn_client_alerts is only shown if ALERT_BOT_TOKEN is set in the environment
        if btn_key == "btn_client_alerts" and not os.getenv("ALERT_BOT_TOKEN"):
            continue
        return True
    return False


def get_main_reply_keyboard(user_id: int) -> ReplyKeyboardMarkup:
    lang = get_user_lang(user_id)
    category_pairs = [
        ("cat_monitoring", "cat_management"),
        ("cat_security", "cat_tools"),
    ]
    keyboard_layout = []
    for cat_a, cat_b in category_pairs:
        row = []
        if _category_has_visible_buttons(cat_a, user_id):
            row.append(KeyboardButton(text=_(cat_a, lang)))
        if _category_has_visible_buttons(cat_b, user_id):
            row.append(KeyboardButton(text=_(cat_b, lang)))
        if row:
            keyboard_layout.append(row)
    keyboard_layout.append([KeyboardButton(text=_("cat_settings", lang))])
    return ReplyKeyboardMarkup(
        keyboard=keyboard_layout,
        resize_keyboard=True,
        is_persistent=True,
        one_time_keyboard=False,
    )


def get_subcategory_keyboard(category_key: str, user_id: int) -> ReplyKeyboardMarkup:
    lang = get_user_lang(user_id)
    is_admin = _is_user_admin(user_id)
    is_root_mode = INSTALL_MODE == "root"
    buttons_in_category = CATEGORY_MAP.get(category_key, [])
    keyboard_rows = []
    current_row = []
    for btn_key in buttons_in_category:
        if btn_key in OWNER_BUTTONS and user_id != ADMIN_USER_ID:
            continue
        config_key = BTN_CONFIG_MAP.get(btn_key)
        if config_key and (not KEYBOARD_CONFIG.get(config_key, True)):
            continue
        if btn_key in ADMIN_ONLY_BTNS and (not is_admin):
            continue
        if btn_key in ROOT_ONLY_BTNS and (not (is_root_mode and is_admin)):
            continue
        # btn_client_alerts is only shown if ALERT_BOT_TOKEN is set in the environment
        if btn_key == "btn_client_alerts" and not os.getenv("ALERT_BOT_TOKEN"):
            continue
        current_row.append(KeyboardButton(text=_(btn_key, lang)))
        if len(current_row) == 2:
            keyboard_rows.append(current_row)
            current_row = []
    if current_row:
        keyboard_rows.append(current_row)
    keyboard_rows.append([KeyboardButton(text=_("btn_back_to_menu", lang))])
    return ReplyKeyboardMarkup(
        keyboard=keyboard_rows,
        resize_keyboard=True,
        is_persistent=True,
        one_time_keyboard=False,
    )


def get_keyboard_settings_inline(lang: str) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for cat_key in CONFIGURABLE_CATEGORIES:
        configurable = [
            (btn_key, BTN_CONFIG_MAP[btn_key])
            for btn_key in CATEGORY_MAP.get(cat_key, [])
            if btn_key in BTN_CONFIG_MAP
        ]
        if not configurable:
            continue
        all_on = all(KEYBOARD_CONFIG.get(cfg, True) for _, cfg in configurable)
        cat_icon = "✅" if all_on else "❌"
        rows.append([
            InlineKeyboardButton(
                text=f"{cat_icon} {_(cat_key, lang)}",
                callback_data=f"toggle_kb_cat_{cat_key}",
            )
        ])
        btn_row: list[InlineKeyboardButton] = []
        for btn_key, config_key in configurable:
            is_enabled = KEYBOARD_CONFIG.get(config_key, True)
            icon = "✅" if is_enabled else "❌"
            btn_row.append(
                InlineKeyboardButton(
                    text=f"{icon} {_(btn_key, lang)}",
                    callback_data=f"toggle_kb_{config_key}",
                )
            )
            if len(btn_row) == 2:
                rows.append(btn_row)
                btn_row = []
        if btn_row:
            rows.append(btn_row)
    rows.append([
        InlineKeyboardButton(
            text=_("btn_back", lang), callback_data="close_kb_settings", style="primary"
        )
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_plugins_settings_inline(lang: str) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    discovered = discover_custom_plugins(include_state=True)

    for cat_key in PLUGIN_CATEGORIES:
        cat_plugins = [p for p in discovered if p["category"] == cat_key]
        if not cat_plugins:
            continue
        all_on = all(bool(p.get("enabled", True)) for p in cat_plugins)
        cat_icon = "✅" if all_on else "❌"
        rows.append([
            InlineKeyboardButton(
                text=f"{cat_icon} {_(f'plugins_cat_{cat_key}', lang)}",
                callback_data=f"toggle_plg_cat_{cat_key}",
            )
        ])
        btn_row: list[InlineKeyboardButton] = []
        for plugin in cat_plugins:
            is_enabled = bool(plugin.get("enabled", True))
            icon = "✅" if is_enabled else "❌"
            title = get_plugin_display_title(plugin, lang)
            btn_row.append(
                InlineKeyboardButton(
                    text=f"{icon} {title}",
                    callback_data=f"toggle_plg_{plugin['token']}",
                )
            )
            if len(btn_row) == 2:
                rows.append(btn_row)
                btn_row = []
        if btn_row:
            rows.append(btn_row)

    if discovered:
        rows.append([
            InlineKeyboardButton(
                text=_("plugins_btn_enable_all", lang),
                callback_data="toggle_plg_all_on",
            ),
            InlineKeyboardButton(
                text=_("plugins_btn_disable_all", lang),
                callback_data="toggle_plg_all_off",
            ),
        ])

    rows.append([
        InlineKeyboardButton(
            text=_("btn_back", lang), callback_data="close_plg_settings", style="primary"
        )
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_manage_users_keyboard(lang: str, *, owner=False):
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=_("btn_add_user", lang), callback_data="add_user"
                ),
                InlineKeyboardButton(
                    text=_("btn_delete_user", lang), callback_data="delete_user"
                ),
            ],
            [
                *([InlineKeyboardButton(
                    text=_("btn_change_group", lang), callback_data="change_group"
                )] if owner else []),
                InlineKeyboardButton(
                    text=_("btn_my_id", lang), callback_data="get_id_inline"
                ),
            ],
            [
                InlineKeyboardButton(
                    text=_("btn_back_to_menu", lang), callback_data="back_to_menu", style="primary"
                )
            ],
        ]
    )


def get_delete_users_keyboard(current_user_id: int):
    lang = get_user_lang(current_user_id)
    buttons = []
    sorted_users = sorted(
        ALLOWED_USERS.items(),
        key=lambda item: USER_NAMES.get(str(item[0]), f"ID: {item[0]}").lower(),
    )
    for uid, user_data in sorted_users:
        if uid == ADMIN_USER_ID:
            continue
        group_key = (
            user_data.get("group", "users")
            if isinstance(user_data, dict)
            else user_data
        )
        user_name = USER_NAMES.get(str(uid), f"ID: {uid}")
        group_display = (
            _("group_admins", lang) if group_key == "admins" else _("group_users", lang)
        )
        button_text = _(
            "delete_user_button_text", lang, user_name=user_name, group=group_display
        )
        if group_key == "admins" and current_user_id not in (ADMIN_USER_ID, uid):
            continue
        callback_data = f"delete_user_{uid}"
        if uid == current_user_id:
            button_text = _(
                "delete_self_button_text",
                lang,
                user_name=user_name,
                group=group_display,
            )
            callback_data = f"request_self_delete_{uid}"
        buttons.append(
            [InlineKeyboardButton(text=button_text, callback_data=callback_data)]
        )
    buttons.append(
        [
            InlineKeyboardButton(
                text=_("btn_back", lang), callback_data="back_to_manage_users", style="primary"
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_change_group_keyboard(admin_user_id: int):
    lang = get_user_lang(admin_user_id)
    buttons = []
    sorted_users = sorted(
        ALLOWED_USERS.items(),
        key=lambda item: USER_NAMES.get(str(item[0]), f"ID: {item[0]}").lower(),
    )
    for uid, user_data in sorted_users:
        if uid == ADMIN_USER_ID:
            continue
        group_key = (
            user_data.get("group", "users")
            if isinstance(user_data, dict)
            else user_data
        )
        user_name = USER_NAMES.get(str(uid), f"ID: {uid}")
        group_display = (
            _("group_admins", lang) if group_key == "admins" else _("group_users", lang)
        )
        button_text = _(
            "delete_user_button_text", lang, user_name=user_name, group=group_display
        )
        buttons.append(
            [
                InlineKeyboardButton(
                    text=button_text, callback_data=f"select_user_change_group_{uid}"
                )
            ]
        )
    buttons.append(
        [
            InlineKeyboardButton(
                text=_("btn_back", lang), callback_data="back_to_manage_users", style="primary"
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_group_selection_keyboard(lang: str, user_id_to_change=None, *, allow_admin=True):
    user_identifier = user_id_to_change or "new"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                *([InlineKeyboardButton(
                    text=_("btn_group_admins", lang),
                    callback_data=f"set_group_{user_identifier}_admins",
                )] if allow_admin else []),
                InlineKeyboardButton(
                    text=_("btn_group_users", lang),
                    callback_data=f"set_group_{user_identifier}_users",
                ),
            ],
            [
                InlineKeyboardButton(
                    text=_("btn_cancel", lang), callback_data="back_to_manage_users", style="danger"
                )
            ],
        ]
    )


def get_self_delete_confirmation_keyboard(user_id: int):
    lang = get_user_lang(user_id)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=_("btn_confirm", lang),
                    callback_data=f"confirm_self_delete_{user_id}",
                    style="success",
                ),
                InlineKeyboardButton(
                    text=_("btn_cancel", lang), callback_data="back_to_delete_users", style="danger"
                ),
            ]
        ]
    )


def get_reboot_confirmation_keyboard(user_id: int):
    lang = get_user_lang(user_id)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=_("btn_reboot_confirm", lang), callback_data="reboot", style="success"
                ),
                InlineKeyboardButton(
                    text=_("btn_reboot_cancel", lang), callback_data="back_to_menu", style="danger"
                ),
            ]
        ]
    )


def get_back_keyboard(lang: str, callback_data="back_to_manage_users"):
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=_("btn_back", lang), callback_data=callback_data, style="primary"
                )
            ]
        ]
    )


def get_alerts_menu_keyboard(user_id: int):
    """Legacy function alias if needed, but we now use get_notifications_start_keyboard"""
    return get_notifications_start_keyboard(user_id)


def get_notifications_start_keyboard(user_id: int):
    lang = get_user_lang(user_id)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=_("notif_btn_global", lang), callback_data="notif_menu_global"),
                InlineKeyboardButton(text=_("notif_btn_nodes", lang), callback_data="notif_menu_nodes_list"),
            ],
            [
                InlineKeyboardButton(text=_("btn_back_to_menu", lang), callback_data="back_to_menu", style="primary")
            ]
        ]
    )


def get_notifications_global_keyboard(user_id: int, master_billing_enabled: bool = False):
    lang = get_user_lang(user_id)
    user_config = ALERTS_CONFIG.get(user_id, {})

    # Agent settings
    res_enabled = user_config.get("resources", False)
    logins_enabled = user_config.get("logins", False)
    bans_enabled = user_config.get("bans", False)

    # Global Node Settings
    nodes_down_enabled = user_config.get("downtime", False)
    nodes_res_enabled = user_config.get("node_resources", False)
    nodes_ssh_enabled = user_config.get("node_logins", False)

    status_yes = _("status_enabled", lang)
    status_no = _("status_disabled", lang)

    return InlineKeyboardMarkup(
        inline_keyboard=[
            # Agent Section
            [InlineKeyboardButton(text=_("notif_btn_toggle_all_agent", lang), callback_data="toggle_all_agent")],
            [
                InlineKeyboardButton(
                    text=_(
                        "alerts_menu_res",
                        lang,
                        status=status_yes if res_enabled else status_no,
                    ),
                    callback_data="toggle_alert_resources",
                )
            ],
            [
                InlineKeyboardButton(
                    text=_(
                        "alerts_menu_logins",
                        lang,
                        status=status_yes if logins_enabled else status_no,
                    ),
                    callback_data="toggle_alert_logins",
                )
            ],
            [
                InlineKeyboardButton(
                    text=_(
                        "alerts_menu_bans",
                        lang,
                        status=status_yes if bans_enabled else status_no,
                    ),
                    callback_data="toggle_alert_bans",
                )
            ],
            [
                InlineKeyboardButton(
                    text=(
                        f"{status_yes if master_billing_enabled else status_no} 💳 "
                        f"{_('billing_toggle_reminder', lang)}"
                    ),
                    callback_data="master_billing_toggle_reminder",
                )
            ],
            # Nodes Global Section
            [InlineKeyboardButton(text=_("notif_btn_toggle_all_nodes", lang), callback_data="toggle_all_nodes")],
            [
                InlineKeyboardButton(
                    text=_(
                        "alerts_menu_downtime",
                        lang,
                        status=status_yes if nodes_down_enabled else status_no,
                    ),
                    callback_data="toggle_alert_downtime",
                )
            ],
            [
                InlineKeyboardButton(
                    text=_(
                        "alerts_menu_res",
                        lang,
                        status=status_yes if nodes_res_enabled else status_no,
                    ),
                    callback_data="toggle_alert_node_resources",
                )
            ],
            [
                InlineKeyboardButton(
                    text=_(
                        "alerts_menu_logins",
                        lang,
                        status=status_yes if nodes_ssh_enabled else status_no,
                    ),
                    callback_data="toggle_alert_node_logins",
                )
            ],
            [InlineKeyboardButton(text=_("btn_back", lang), callback_data="back_to_notif_menu", style="primary")],
        ]
    )


def get_notifications_nodes_list_keyboard(nodes_dict: dict, lang: str):
    buttons = []
    for token, node_data in nodes_dict.items():
        name = node_data.get("name", "Unknown")
        buttons.append(
            [
                InlineKeyboardButton(
                    text=f"⚙️ {name}", callback_data=f"notif_select_node_{token}"
                )
            ]
        )
    buttons.append(
        [
            InlineKeyboardButton(
                text=_("btn_back", lang), callback_data="back_to_notif_menu", style="primary"
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_notifications_node_settings_keyboard(token: str, node: dict, user_id: int):
    lang = get_user_lang(user_id)
    user_config = ALERTS_CONFIG.get(user_id, {})

    # Downtime
    key_down = f"node_{node['id']}_downtime"
    if key_down in user_config:
        val_down = user_config[key_down]
        status_down = _("status_enabled", lang) if val_down else _("status_disabled", lang)
    else:
        # Fallback to global
        global_down = user_config.get("downtime", False)
        status_down = f"Global ({_('status_enabled', lang) if global_down else _('status_disabled', lang)})"

    # Resources
    key_res = f"node_{node['id']}_node_resources"
    if key_res in user_config:
        val_res = user_config[key_res]
        status_res = _("status_enabled", lang) if val_res else _("status_disabled", lang)
    else:
        # Fallback to global
        global_res = user_config.get("node_resources", False)
        status_res = f"Global ({_('status_enabled', lang) if global_res else _('status_disabled', lang)})"

    # SSH Logins
    key_ssh = f"node_{node['id']}_node_logins"
    if key_ssh in user_config:
        val_ssh = user_config[key_ssh]
        status_ssh = _("status_enabled", lang) if val_ssh else _("status_disabled", lang)
    else:
        # Fallback to global
        global_ssh = user_config.get("node_logins", False)
        status_ssh = f"Global ({_('status_enabled', lang) if global_ssh else _('status_disabled', lang)})"

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"{_('alerts_menu_downtime', lang, status='')} : {status_down}",
                    callback_data=f"toggle_node_{token}_downtime",
                )
            ],
            [
                InlineKeyboardButton(
                    text=f"{_('alerts_menu_res', lang, status='')} : {status_res}",
                    callback_data=f"toggle_node_{token}_node_resources",
                )
            ],
            [
                InlineKeyboardButton(
                    text=f"{_('alerts_menu_logins', lang, status='')} : {status_ssh}",
                    callback_data=f"toggle_node_{token}_node_logins",
                )
            ],
            [
                InlineKeyboardButton(
                    text=(
                        f"💳 {_('billing_toggle_reminder', lang)} : "
                        + _("status_enabled" if node.get("reminder_enabled", False) else "status_disabled", lang)
                    ),
                    callback_data=f"billing_toggle_reminder_{token}",
                )
            ],
            [InlineKeyboardButton(text=_("btn_back", lang), callback_data="notif_menu_nodes_list", style="primary")],
        ]
    )


def get_nodes_list_keyboard(nodes_dict: dict, lang: str) -> InlineKeyboardMarkup:
    buttons = []
    for token, node_data in nodes_dict.items():
        name = node_data.get("name", "Unknown")
        icon = node_data.get("status_icon", "❓")
        buttons.append(
            [
                InlineKeyboardButton(
                    text=f"{name} {icon}", callback_data=f"node_select_{token}"
                )
            ]
        )
    buttons.append(
        [
            InlineKeyboardButton(
                text=_("node_btn_add", lang), callback_data="node_add_new"
            ),
            InlineKeyboardButton(
                text=_("node_btn_delete", lang), callback_data="node_delete_menu"
            ),
        ]
    )
    buttons.append(
        [
            InlineKeyboardButton(
                text=_("btn_back_to_menu", lang), callback_data="back_to_menu", style="primary"
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_nodes_delete_keyboard(nodes_dict: dict, lang: str) -> InlineKeyboardMarkup:
    buttons = []
    for token, node_data in nodes_dict.items():
        name = node_data.get("name", "Unknown")
        buttons.append(
            [
                InlineKeyboardButton(
                    text=f"🗑 {name}", callback_data=f"node_delete_confirm_{token}"
                )
            ]
        )
    buttons.append(
        [
            InlineKeyboardButton(
                text=_("btn_back", lang), callback_data="nodes_list_refresh", style="primary"
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_node_management_keyboard(
    token: str, lang: str, user_id: int, is_globally_muted: bool = False, page: int = 1
) -> InlineKeyboardMarkup:
    layout = []

    if page == 1:
        layout.append([
            InlineKeyboardButton(text=_("btn_selftest", lang), callback_data=f"node_cmd_{token}_selftest"),
            InlineKeyboardButton(text=_("btn_uptime", lang), callback_data=f"node_cmd_{token}_uptime")
        ])
        layout.append([
            InlineKeyboardButton(text=_("btn_traffic", lang), callback_data=f"node_cmd_{token}_traffic"),
            InlineKeyboardButton(text=_("btn_top", lang), callback_data=f"node_cmd_{token}_top")
        ])
        layout.append([
            InlineKeyboardButton(text=_("btn_speedtest", lang), callback_data=f"node_cmd_{token}_speedtest"),
            InlineKeyboardButton(text=_("btn_services", lang), callback_data=f"node_services_{token}")
        ])
        if user_id == ADMIN_USER_ID:
            layout.append([
                InlineKeyboardButton(text=_("node_page_next", lang), callback_data=f"node_page_2_{token}")
            ])

    elif page == 2 and user_id == ADMIN_USER_ID:
        is_muted_icon = "🔕" if is_globally_muted else "🔔"
        layout.append(
            [
                InlineKeyboardButton(text=_("node_btn_rename", lang), callback_data=f"node_rename_{token}"),
                InlineKeyboardButton(
                    text=f"{is_muted_icon} " + _("node_btn_alert_bot", lang), callback_data=f"node_global_mute_{token}"
                ),
                InlineKeyboardButton(text=_("btn_node_update_system", lang), callback_data=f"node_cmd_{token}_update"),
            ]
        )
        if KEYBOARD_CONFIG.get("enable_billing", True):
            layout.append([
                InlineKeyboardButton(text=_("btn_billing", lang), callback_data=f"node_billing_{token}")
            ])
        layout.append([
            InlineKeyboardButton(text=_("btn_reboot", lang), callback_data=f"node_cmd_{token}_reboot")
        ])
        layout.append([
            InlineKeyboardButton(text=_("node_page_prev", lang), callback_data=f"node_page_1_{token}")
        ])

    layout.append([
        InlineKeyboardButton(text=_("btn_back", lang), callback_data="nodes_list_refresh")
    ])

    return InlineKeyboardMarkup(inline_keyboard=layout)


def get_node_billing_keyboard(token: str, node: dict, lang: str) -> InlineKeyboardMarkup:

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=_("billing_forecast_btn", lang), callback_data=f"billing_forecast_{token}"
                )
            ],
            [
                InlineKeyboardButton(
                    text=_("billing_change_amount", lang), callback_data=f"billing_change_amount_{token}"
                ),
                InlineKeyboardButton(
                    text=_("billing_change_currency", lang), callback_data=f"billing_change_currency_{token}"
                ),
            ],
            [
                InlineKeyboardButton(
                    text=_("billing_change_period", lang), callback_data=f"billing_change_period_{token}"
                ),
                InlineKeyboardButton(
                    text=_("billing_shift_date", lang), callback_data=f"billing_shift_date_{token}"
                ),
            ],
            [
                InlineKeyboardButton(
                    text=_("btn_back", lang), callback_data=f"node_select_{token}", style="primary"
                )
            ]
        ]
    )


def get_master_billing_keyboard(master_billing: dict, lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=_("billing_forecast_btn", lang), callback_data="master_billing_forecast"
                )
            ],
            [
                InlineKeyboardButton(
                    text=_("billing_change_amount", lang), callback_data="master_billing_change_amount"
                ),
                InlineKeyboardButton(
                    text=_("billing_change_currency", lang), callback_data="master_billing_change_currency"
                ),
            ],
            [
                InlineKeyboardButton(
                    text=_("billing_change_period", lang), callback_data="master_billing_change_period"
                ),
                InlineKeyboardButton(
                    text=_("billing_shift_date", lang), callback_data="master_billing_shift_date"
                ),
            ],
            [
                InlineKeyboardButton(
                    text=_("btn_back", lang), callback_data="back_to_menu", style="primary"
                )
            ]
        ]
    )


def get_billing_period_keyboard(
    token: str, is_master: bool, current_period: int, lang: str
) -> InlineKeyboardMarkup:
    cb_prefix = "master_billing_set_period_" if is_master else f"billing_set_period_{token}_"
    back_cb = "master_billing_menu" if is_master else f"node_billing_{token}"

    def _btn(months: int) -> InlineKeyboardButton:
        label = _(f"billing_period_{months}", lang)
        if current_period == months:
            label = f"✅ {label}"
        return InlineKeyboardButton(text=label, callback_data=f"{cb_prefix}{months}")

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [_btn(1), _btn(3)],
            [_btn(6), _btn(12)],
            [
                InlineKeyboardButton(
                    text=_("btn_back", lang), callback_data=back_cb, style="primary"
                )
            ],
        ]
    )


def get_billing_currency_keyboard(token: str, is_master: bool, lang: str) -> InlineKeyboardMarkup:
    cb_prefix = "master_billing_set_cur_" if is_master else f"billing_set_cur_{token}_"
    back_cb = "master_billing_menu" if is_master else f"node_billing_{token}"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=_("billing_currency_eur", lang), callback_data=f"{cb_prefix}€"
                )
            ],
            [
                InlineKeyboardButton(
                    text=_("billing_currency_usd", lang), callback_data=f"{cb_prefix}$"
                )
            ],
            [
                InlineKeyboardButton(
                    text=_("billing_currency_rub", lang), callback_data=f"{cb_prefix}₽"
                )
            ],
            [
                InlineKeyboardButton(
                    text=_("btn_back", lang), callback_data=back_cb, style="primary"
                )
            ]
        ]
    )


def get_node_services_keyboard(token: str, services: list, lang: str) -> InlineKeyboardMarkup:
    """Keyboard for node services management"""
    buttons = []
    for svc in services:
        name = svc.get("name", "unknown")
        status = svc.get("status", "unknown")
        icon = "🟢" if status == "running" else "🔴"
        buttons.append([
            InlineKeyboardButton(
                text=f"{icon} {name}",
                callback_data=f"nsd_{token}_{name}"
            )
        ])
    buttons.append([
        InlineKeyboardButton(
            text=_("btn_back", lang), callback_data=f"node_select_{token}", style="primary"
        )
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_node_service_actions_keyboard(
    token: str, service: str, status: str, lang: str, svc_type: str = "systemd"
) -> InlineKeyboardMarkup:
    """Keyboard for service actions (start/stop/restart)"""
    # Use short type code: d=docker, s=systemd (to fit 64 byte limit)
    t = "d" if svc_type == "docker" else "s"
    actions = []
    if status == "running":
        actions.append(
            InlineKeyboardButton(
                text=_("web_services_btn_stop", lang),
                callback_data=f"nsa_{token}_{service}_{t}_stop"
            )
        )
    else:
        actions.append(
            InlineKeyboardButton(
                text=_("web_services_btn_start", lang),
                callback_data=f"nsa_{token}_{service}_{t}_start"
            )
        )
    actions.append(
        InlineKeyboardButton(
            text=_("web_services_btn_restart", lang),
            callback_data=f"nsa_{token}_{service}_{t}_restart"
        )
    )
    return InlineKeyboardMarkup(inline_keyboard=[
        actions,
        [InlineKeyboardButton(text=_("btn_back", lang), callback_data=f"node_services_{token}", style="primary")]
    ])


def get_backups_menu_keyboard(lang: str, interval_label: str) -> InlineKeyboardMarkup:
    """Backups main menu keyboard"""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=_("btn_backup_traffic", lang), callback_data="open_traffic_backups"),
                InlineKeyboardButton(text=_("btn_backup_config", lang), callback_data="open_config_backups"),
            ],
            [
                InlineKeyboardButton(text=_("btn_backup_logs", lang), callback_data="open_logs_backups"),
                InlineKeyboardButton(text=_("btn_backup_nodes", lang), callback_data="open_nodes_backups"),
            ],
            [
                InlineKeyboardButton(
                    text=_("btn_backup_timer_settings", lang), callback_data="open_backup_timer_settings"
                ),
                InlineKeyboardButton(text=interval_label, callback_data="backup_interval_noop"),
            ],
            [
                InlineKeyboardButton(text=_("btn_backup_delete_menu", lang), callback_data="open_backup_delete_menu"),
            ],
            [InlineKeyboardButton(text=_("btn_close", lang), callback_data="close_backups_menu", style="danger")],
        ]
    )


def get_backup_timer_settings_keyboard(lang: str, is_enabled: bool) -> InlineKeyboardMarkup:
    toggle_key = "btn_backup_toggle_off" if is_enabled else "btn_backup_toggle_on"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=_("btn_backup_interval_minus", lang), callback_data="backup_interval_dec"),
                InlineKeyboardButton(text=_("btn_backup_interval_plus", lang), callback_data="backup_interval_inc"),
            ],
            [
                InlineKeyboardButton(text=_(toggle_key, lang), callback_data="backup_toggle_enabled"),
            ],
            [
                InlineKeyboardButton(text=_("btn_backup_timer_reset", lang), callback_data="backup_interval_reset"),
            ],
            [
                InlineKeyboardButton(text=_("btn_back", lang), callback_data="back_to_backups_main", style="primary"),
            ],
        ]
    )
