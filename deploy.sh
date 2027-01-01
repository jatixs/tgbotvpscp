#!/bin/bash

run_logged() {
    local log_file="$1"
    local mode="$2"
    shift 2
    local tee_args=()
    if [ "$mode" = "append" ]; then
        tee_args=(-a)
    elif [ "$mode" != "overwrite" ]; then
        return 2
    fi
    "$@" 2>&1 | sudo tee "${tee_args[@]}" "$log_file" >/dev/null
    local command_status=${PIPESTATUS[0]}
    return "$command_status"
}

GIT_BRANCH="main"
AUTO_AGENT_URL=""
AUTO_NODE_TOKEN=""
AUTO_MODE=false
MIGRATE_ARGS=""
CLI_LANG=""
ORIGINAL_ARGS=("$@")

for ((i=1; i<=$#; i++)); do
    arg="${!i}"
    case "$arg" in
        --node-deploy=*) NODE_BACKEND="${arg#*=}" ;;
        --node-mode=*) NODE_MODE="${arg#*=}" ;;
        --agent=*) AUTO_AGENT_URL="${arg#*=}"; AUTO_MODE=true ;;
        --token=*) AUTO_NODE_TOKEN="${arg#*=}"; AUTO_MODE=true ;;
        --branch=*) GIT_BRANCH="${arg#*=}" ;;
        --lang=*) CLI_LANG="${arg#*=}" ;;
        --lang|-l)
            next_idx=$((i+1))
            if [ $next_idx -le $# ]; then
                CLI_LANG="${!next_idx}"
            fi
            ;;
        main|develop) GIT_BRANCH="$arg" ;;
    esac
done

export DEBIAN_FRONTEND=noninteractive
export NEEDRESTART_MODE=a

if [ -d /etc/needrestart/conf.d ]; then
    echo "\$nrconf{restart} = 'a';" | sudo tee /etc/needrestart/conf.d/tgbot-noninteractive.conf >/dev/null 2>&1 || true
    echo "\$nrconf{kernelhints} = 0;" | sudo tee -a /etc/needrestart/conf.d/tgbot-noninteractive.conf >/dev/null 2>&1 || true
fi
sudo mkdir -p /etc/apt/apt.conf.d 2>/dev/null || true
echo 'DPkg::Lock::Timeout "60";' | sudo tee /etc/apt/apt.conf.d/99tgbot-noninteractive >/dev/null 2>&1 || true
echo 'Dpkg::Options { "--force-confdef"; "--force-confold"; };' | sudo tee -a /etc/apt/apt.conf.d/99tgbot-noninteractive >/dev/null 2>&1 || true

BOT_INSTALL_PATH="/opt/tg-bot"
SERVICE_NAME="tg-bot"
WATCHDOG_SERVICE_NAME="tg-watchdog"
NODE_SERVICE_NAME="tg-node"
SERVICE_USER="tgbot"
PYTHON_BIN="/usr/bin/python3"
VENV_PATH="${BOT_INSTALL_PATH}/venv"
README_FILE="${BOT_INSTALL_PATH}/README.md"
DOCKER_COMPOSE_FILE="${BOT_INSTALL_PATH}/docker-compose.yml"
ENV_FILE="${BOT_INSTALL_PATH}/.env"
LEGACY_SECURITY_KEY_FILE="${BOT_INSTALL_PATH}/config/security.key"
ENV_BACKUP_FILE="/root/.tgbot_env.bak"
LEGACY_ENV_BACKUP_FILE="/tmp/tgbot_env.bak"

if [ -f "${LEGACY_ENV_BACKUP_FILE}" ] && [ ! -f "${ENV_BACKUP_FILE}" ]; then
    sudo install -m 600 "${LEGACY_ENV_BACKUP_FILE}" "${ENV_BACKUP_FILE}"
    sudo rm -f "${LEGACY_ENV_BACKUP_FILE}"
fi

GITHUB_REPO="jatixs/tgbotvpscp"
GITHUB_REPO_URL="https://github.com/${GITHUB_REPO}.git"

C_RESET='\033[0m'; C_RED='\033[0;31m'; C_GREEN='\033[0;32m'; C_YELLOW='\033[0;33m'; C_BLUE='\033[0;34m'; C_CYAN='\033[0;36m'; C_BOLD='\033[1m'
msg_info() { echo -e "${C_CYAN}🔵 $1${C_RESET}"; }; msg_success() { echo -e "${C_GREEN}✅ $1${C_RESET}"; }; msg_warning() { echo -e "${C_YELLOW}⚠️  $1${C_RESET}"; }; msg_error() { echo -e "${C_RED}❌ $1${C_RESET}"; };

# --- Language Selection and Dispatch ---
TARGET_LANG=""

# 1. Check CLI parameter --lang
if [ -n "$CLI_LANG" ]; then
    case "${CLI_LANG,,}" in
        ru|russian) TARGET_LANG="ru" ;;
        en|english) TARGET_LANG="en" ;;
    esac
fi

# 2. Check environment variables
if [ -z "$TARGET_LANG" ]; then
    for env_val in "$DEFAULT_LANGUAGE" "$DEPLOY_LANG" "$TG_DEFAULT_LANGUAGE"; do
        if [ -n "$env_val" ]; then
            case "${env_val,,}" in
                ru|russian) TARGET_LANG="ru"; break ;;
                en|english) TARGET_LANG="en"; break ;;
            esac
        fi
    done
fi

# 3. Check active .env file
if [ -z "$TARGET_LANG" ] && [ -f "${ENV_FILE}" ]; then
    val=$( (sudo grep -E '^[[:space:]]*DEFAULT_LANGUAGE=' "${ENV_FILE}" 2>/dev/null || grep -E '^[[:space:]]*DEFAULT_LANGUAGE=' "${ENV_FILE}" 2>/dev/null) | tail -n 1 | cut -d'=' -f2- | tr -d '"'\'' ' | tr -d '\r\n')
    case "${val,,}" in
        ru|russian) TARGET_LANG="ru" ;;
        en|english) TARGET_LANG="en" ;;
    esac
fi

# 4. Check backup .env file
if [ -z "$TARGET_LANG" ] && [ -f "${ENV_BACKUP_FILE}" ]; then
    val=$( (sudo grep -E '^[[:space:]]*DEFAULT_LANGUAGE=' "${ENV_BACKUP_FILE}" 2>/dev/null || grep -E '^[[:space:]]*DEFAULT_LANGUAGE=' "${ENV_BACKUP_FILE}" 2>/dev/null) | tail -n 1 | cut -d'=' -f2- | tr -d '"'\'' ' | tr -d '\r\n')
    case "${val,,}" in
        ru|russian) TARGET_LANG="ru" ;;
        en|english) TARGET_LANG="en" ;;
    esac
fi

# 5. Interactive prompt if not detected in ENV
if [ -z "$TARGET_LANG" ]; then
    if [ "$AUTO_MODE" = true ] || [ ! -t 0 ]; then
        TARGET_LANG="ru"
    else
        clear 2>/dev/null || true
        echo -e "${C_CYAN}╔═══════════════════════════════════════════════════════╗${C_RESET}"
        echo -e "${C_CYAN}║         VPS Manager Bot — Deployment Wizard           ║${C_RESET}"
        echo -e "${C_CYAN}╚═══════════════════════════════════════════════════════╝${C_RESET}"
        echo -e "  ${C_BOLD}Выберите язык установки / Select language:${C_RESET}"
        echo "--------------------------------------------------------"
        echo -e "  1) ${C_GREEN}Русский${C_RESET} (Russian) [По умолчанию / Default]"
        echo -e "  2) ${C_GREEN}English${C_RESET}"
        echo "--------------------------------------------------------"
        read -p "$(echo -e "${C_BOLD}Ваш выбор / Your choice [1-2] (default: 1): ${C_RESET}")" lang_choice
        case "$lang_choice" in
            2|[eE][nN]|[eE][nN][gG]*) TARGET_LANG="en" ;;
            *) TARGET_LANG="ru" ;;
        esac
    fi
fi

export DEFAULT_LANGUAGE="$TARGET_LANG"

# If English is selected in deploy.sh, switch to deploy_en.sh
if [ "$TARGET_LANG" = "en" ]; then
    FORWARD_ARGS=()
    skip_next=false
    for arg in "${ORIGINAL_ARGS[@]}"; do
        if [ "$skip_next" = true ]; then
            skip_next=false
            continue
        fi
        case "$arg" in
            --lang=*) ;;
            --lang|-l) skip_next=true ;;
            *) FORWARD_ARGS+=("$arg") ;;
        esac
    done
    FORWARD_ARGS=("--lang=en" "${FORWARD_ARGS[@]}")

    local_script=""
    if [ -n "${BASH_SOURCE[0]}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
        script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd)"
        if [ -f "${script_dir}/deploy_en.sh" ]; then
            local_script="${script_dir}/deploy_en.sh"
        fi
    fi
    if [ -z "$local_script" ] && [ -f "./deploy_en.sh" ]; then
        local_script="./deploy_en.sh"
    elif [ -z "$local_script" ] && [ -f "${BOT_INSTALL_PATH}/deploy_en.sh" ]; then
        local_script="${BOT_INSTALL_PATH}/deploy_en.sh"
    fi

    if [ -n "$local_script" ]; then
        exec bash "$local_script" "${FORWARD_ARGS[@]}"
    else
        raw_url="https://raw.githubusercontent.com/${GITHUB_REPO}/${GIT_BRANCH}/deploy_en.sh"
        tmp_script=$(mktemp /tmp/tgbot_deploy_XXXXXX.sh 2>/dev/null || echo "/tmp/tgbot_deploy_en.sh")
        if command -v wget >/dev/null 2>&1; then
            wget -qO "$tmp_script" "$raw_url"
        elif command -v curl >/dev/null 2>&1; then
            curl -fsSL -o "$tmp_script" "$raw_url"
        else
            msg_error "Neither wget nor curl found to download deploy_en.sh."
            exit 1
        fi
        chmod +x "$tmp_script"
        exec bash "$tmp_script" "${FORWARD_ARGS[@]}"
    fi
fi
# --- End Language Selection ---

msg_question() {
    local prompt="$1"
    local var_name="$2"
    if [ -z "${!var_name}" ]; then
        read -p "$(echo -e "${C_YELLOW}❓ $prompt${C_RESET}")" $var_name
    fi
}

generate_fernet_key() {
    "${PYTHON_BIN}" - <<'PY'
import base64
import os

print(base64.urlsafe_b64encode(os.urandom(32)).decode())
PY
}

is_node_context() {
    if [ "${FORCE_NODE_MODE:-no}" = "yes" ]; then
        return 0
    fi
    if [ "${IS_NODE:-no}" = "yes" ]; then
        return 0
    fi
    if [ -f "${ENV_FILE}" ] && grep -q '^MODE=node' "${ENV_FILE}"; then
        return 0
    fi
    return 1
}

ensure_data_encryption_key() {
    if is_node_context; then
        return 0
    fi

    if [ -n "$DATA_ENCRYPTION_KEY" ]; then
        export DATA_ENCRYPTION_KEY
        return 0
    fi

    DATA_ENCRYPTION_KEY=$(generate_fernet_key)
    export DATA_ENCRYPTION_KEY
    msg_warning "DATA_ENCRYPTION_KEY отсутствовал. Сгенерирован новый ключ шифрования."
}

spinner() {
    local pid=$1
    local msg=$2
    local spin='|/-\'
    local i=0
    while kill -0 $pid 2>/dev/null; do
        i=$(( (i+1) % 4 ))
        printf "\r${C_BLUE}⏳ ${spin:$i:1} ${msg}...${C_RESET}"
        sleep .1
    done
    printf "\r"
}

APT_LOCK_FILES="/var/lib/dpkg/lock-frontend /var/lib/dpkg/lock /var/lib/apt/lists/lock /var/cache/apt/archives/lock"
APT_LOCK_WAIT_MAX=600

apt_lock_busy() {
    # Without fuser, rely on APT's lock timeout and retries. A running
    # unattended-upgrade-shutdown helper does not imply a held lock.
    command -v fuser >/dev/null 2>&1 || return 1
    sudo fuser $APT_LOCK_FILES >/dev/null 2>&1
}

# Unattended-upgrades or a parallel apt run holds the dpkg lock; wait instead of failing with code 100.
wait_for_apt_lock() {
    local waited=0
    while apt_lock_busy; do
        if [ $waited -eq 0 ]; then
            msg_warning "Менеджер пакетов занят другим процессом (apt/dpkg), ожидаю освобождения блокировки..."
        fi
        if [ $waited -ge $APT_LOCK_WAIT_MAX ]; then
            msg_error "Блокировка apt/dpkg не освободилась за $((APT_LOCK_WAIT_MAX / 60)) мин. Продолжаю, но установка пакетов может не удаться."
            return 1
        fi
        sleep 5
        waited=$((waited + 5))
    done
    if [ $waited -gt 0 ]; then
        msg_success "Блокировка apt/dpkg освобождена (ожидание ${waited} с)."
    fi
    return 0
}

run_with_spinner() {
    local msg=$1
    shift
    local is_apt=0
    case " $* " in *" apt-get "*) is_apt=1 ;; esac
    if [ $is_apt -eq 1 ]; then wait_for_apt_lock; fi

    local attempt=1
    local exit_code=0
    while true; do
        ( export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=a; "$@" >> /tmp/${SERVICE_NAME}_install.log 2>&1 ) &
        local pid=$!
        spinner "$pid" "$msg"
        wait $pid
        exit_code=$?
        echo -ne "\033[2K\r"
        if [ $exit_code -ne 0 ] && [ $is_apt -eq 1 ] && [ $attempt -lt 3 ] \
            && tail -n 20 /tmp/${SERVICE_NAME}_install.log | grep -q "Could not get lock\|Unable to acquire the dpkg"; then
            attempt=$((attempt + 1))
            msg_warning "apt не смог получить блокировку, повторная попытка ${attempt}/3: '$msg'"
            sleep 5
            wait_for_apt_lock
            continue
        fi
        break
    done
    if [ $exit_code -ne 0 ]; then
        msg_error "Ошибка во время '$msg'. Код: $exit_code"
        msg_error "Подробности в логе: /tmp/${SERVICE_NAME}_install.log"
        echo -e "${C_YELLOW}Последние строки лога (/tmp/${SERVICE_NAME}_install.log):${C_RESET}"
        tail -n 15 /tmp/${SERVICE_NAME}_install.log | grep -v "is already the newest version" | tail -n 10
    fi
    return $exit_code
}

get_local_version() { 
    if [ -f "${ENV_FILE}" ]; then
        local ver_env=$(grep '^INSTALLED_VERSION=' "${ENV_FILE}" | cut -d'=' -f2 | tr -d '"')
        if [ -n "$ver_env" ]; then
            echo "$ver_env"
            return
        fi
    fi
    if [ -f "$README_FILE" ]; then 
        grep -oP 'img\.shields\.io/badge/version-v\K[\d\.]+' "$README_FILE" || echo "Не найдена"
    else 
        echo "Не установлен"
    fi 
}

INSTALL_TYPE="НЕТ"; STATUS_MESSAGE="Проверка не проводилась."
INTEGRITY_STATUS=""
# Set by update_bot so install_node_logic prints "update" wording instead of "install".
NODE_OP_UPDATE=""

op_header() { echo -e "\n${C_BOLD}=== $1 ===${C_RESET}"; }

# "NODE" / "AGENT" — label of what is currently installed.
target_label() {
    if [ -f "${ENV_FILE}" ] && grep -q "MODE=node" "${ENV_FILE}"; then echo "НОДЫ"; else echo "АГЕНТА"; fi
}

mode_label() {
    local runtime=$1 mode=$2
    local m="Secure"; if [ "$mode" == "root" ]; then m="Root"; fi
    echo "${runtime} - ${m}"
}

# "Install AGENT (Systemd - Secure)" on a clean host, "Reinstall …" over an existing install.
agent_install_header() {
    local verb="Установка"
    if [ -d "${BOT_INSTALL_PATH}" ] && [ -f "${ENV_FILE}" ]; then verb="Переустановка"; fi
    op_header "${verb} АГЕНТА ($(mode_label "$1" "$2"))"
}

ensure_integrity_tools_available() {
    # 1. If BOT_INSTALL_PATH already has updated manage.py with integrity, we're good
    if [ -f "${BOT_INSTALL_PATH}/manage.py" ] && grep -q "integrity" "${BOT_INSTALL_PATH}/manage.py" 2>/dev/null; then
        return 0
    fi
    # 2. If BOT_INSTALL_PATH has core/integrity.py that can be run directly, we're good
    if [ -f "${BOT_INSTALL_PATH}/core/integrity.py" ]; then
        return 0
    fi

    # 3. If running deploy.sh from a directory that has core/integrity.py and manage.py
    local script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd)"
    if [ -f "${script_dir}/core/integrity.py" ] && [ -f "${script_dir}/manage.py" ] && grep -q "integrity" "${script_dir}/manage.py" 2>/dev/null; then
        sudo mkdir -p "${BOT_INSTALL_PATH}/core" 2>/dev/null || true
        sudo cp -f "${script_dir}/core/integrity.py" "${BOT_INSTALL_PATH}/core/integrity.py" 2>/dev/null || true
        sudo cp -f "${script_dir}/manage.py" "${BOT_INSTALL_PATH}/manage.py" 2>/dev/null || true
        if [ -f "${ENV_FILE}" ] && grep -Eq '^INSTALL_MODE="?secure"?$' "${ENV_FILE}"; then
            sudo chown ${SERVICE_USER}:${SERVICE_USER} "${BOT_INSTALL_PATH}/core/integrity.py" "${BOT_INSTALL_PATH}/manage.py" 2>/dev/null || true
        fi
        return 0
    fi

    # 4. If BOT_INSTALL_PATH has git, fetch and checkout manage.py and core/integrity.py from origin/$GIT_BRANCH
    if [ -d "${BOT_INSTALL_PATH}/.git" ]; then
        cd "${BOT_INSTALL_PATH}" || return 1
        local exec_cmd=""
        if [ "$(stat -c %U "$BOT_INSTALL_PATH/.git")" = "$SERVICE_USER" ]; then exec_cmd="sudo -u ${SERVICE_USER}"; fi
        $exec_cmd git fetch origin "$GIT_BRANCH" >/dev/null 2>&1 || true
        $exec_cmd git checkout "origin/${GIT_BRANCH}" -- manage.py core/integrity.py >/dev/null 2>&1 || true
        cd - >/dev/null 2>&1 || true
    fi

    # 5. Check again
    if [ -f "${BOT_INSTALL_PATH}/manage.py" ] && grep -q "integrity" "${BOT_INSTALL_PATH}/manage.py" 2>/dev/null; then
        return 0
    fi
    if [ -f "${BOT_INSTALL_PATH}/core/integrity.py" ]; then
        return 0
    fi

    return 1
}

# Run Git and the checker as the owner of the checkout in secure installations.
agent_git() {
    local runner=()
    if [ "$(stat -c %U "$BOT_INSTALL_PATH/.git")" = "$SERVICE_USER" ]; then
        runner=(sudo -u "$SERVICE_USER")
    fi
    "${runner[@]}" git -C "$BOT_INSTALL_PATH" "$@"
}

run_integrity_cmd() (
    local py_bin="python3" tool="$BOT_INSTALL_PATH/core/integrity.py"
    local runner=()
    if [ -x "${VENV_PATH}/bin/python3" ]; then py_bin="${VENV_PATH}/bin/python3"; fi
    if [ "$(stat -c %U "$BOT_INSTALL_PATH/.git")" = "$SERVICE_USER" ]; then
        runner=(sudo -u "$SERVICE_USER")
    fi

    # Legacy checkers only understand origin/<branch>. Give them a private,
    # temporary local ref to the installed revision without moving origin/main.
    if [[ "$1" == check || "$1" == backup ]]; then
        local action="$1" branch="$GIT_BRANCH"
        shift
        if ! grep -q -- '--upstream' "$tool"; then
            if [ "${1:-}" = --upstream ]; then
                shift
            else
                local commit ref
                commit=$(agent_git rev-parse --verify 'refs/tgbot/installed^{commit}' 2>/dev/null || agent_git rev-parse --verify HEAD) || return 1
                branch="tgbot-integrity-$BASHPID-$RANDOM"
                ref="refs/remotes/origin/$branch"
                agent_git update-ref "$ref" "$commit" "" || return 1
                trap 'agent_git update-ref -d "$ref" "$commit"' EXIT
            fi
        fi
        set -- "$action" --branch "$branch" "$@"
    fi
    "${runner[@]}" "$py_bin" "$tool" "$@" --repo-root "$BOT_INSTALL_PATH"
)

check_integrity() {
    INTEGRITY_STATUS=""
    if [ ! -d "${BOT_INSTALL_PATH}" ] || [ ! -f "${ENV_FILE}" ]; then
        INSTALL_TYPE="НЕТ"; STATUS_MESSAGE="Бот не установлен."; return;
    fi

    DEPLOY_MODE_FROM_ENV=$(grep '^DEPLOY_MODE=' "${ENV_FILE}" | cut -d'=' -f2 | tr -d '"' || echo "systemd")
    IS_NODE=$(grep -q "MODE=node" "${ENV_FILE}" && echo "yes" || echo "no")

    if [ "$IS_NODE" == "yes" ]; then
        INTEGRITY_STATUS="${C_GREEN}🛡️ Режим НОДЫ (Git не требуется)${C_RESET}"
    elif [ -d "${BOT_INSTALL_PATH}/.git" ]; then
        cd "${BOT_INSTALL_PATH}" || return
        local json_report=""
        if ensure_integrity_tools_available; then
            json_report=$(run_integrity_cmd check --json 2>/dev/null || true)
        fi

        if [ -n "$json_report" ]; then
            local status=$(echo "$json_report" | grep -oP '"status":\s*"\K[^"]+' | head -n 1)
            local mod_count=$(echo "$json_report" | grep -c '"local_sha256"')
            if [ "$status" == "OK" ]; then
                INTEGRITY_STATUS="${C_GREEN}🛡️ SHA-256 подтвержден (установленная версия)${C_RESET}"
            elif [ "$status" == "CUSTOM_ACTIVE" ]; then
                INTEGRITY_STATUS="${C_GREEN}🛡️ SHA-256 подтвержден + 🧩 Кастом активен${C_RESET}"
            elif [ "$status" == "MODIFIED" ]; then
                INTEGRITY_STATUS="${C_YELLOW}⚠️ Локальные изменения (${mod_count} файлов)${C_RESET}"
            else
                INTEGRITY_STATUS="${C_YELLOW}⚠️ Ошибка проверки целостности${C_RESET}"
            fi
        else
            git fetch origin "$GIT_BRANCH" >/dev/null 2>&1
            local FILES_TO_CHECK="core modules bot.py watchdog.py migrate.py manage.py network_validation.py"
            local EXISTING_FILES=""
            for f in $FILES_TO_CHECK; do
                if [ -e "${BOT_INSTALL_PATH}/$f" ]; then EXISTING_FILES="$EXISTING_FILES $f"; fi
            done
            if [ -z "$EXISTING_FILES" ]; then
                INTEGRITY_STATUS="${C_YELLOW}⚠️ Файлы не найдены${C_RESET}"
            else
                local DIFF=$(git diff --name-only HEAD -- $EXISTING_FILES 2>/dev/null | grep -v '^core/static/vendor/')
                if [ -n "$DIFF" ]; then
                    INTEGRITY_STATUS="${C_YELLOW}⚠️ Файлы изменены локально${C_RESET}"
                else
                    INTEGRITY_STATUS="${C_GREEN}🛡️ Код подтвержден${C_RESET}"
                fi
            fi
        fi
        cd - >/dev/null
    else
        INTEGRITY_STATUS="${C_YELLOW}⚠️ Git не найден${C_RESET}"
    fi

    if [ "$IS_NODE" == "yes" ]; then
        INSTALL_TYPE="НОДА (Клиент)"
        if { [ "$DEPLOY_MODE_FROM_ENV" = docker ] && docker ps --format '{{.Names}}' | grep -qx tg-node; } || systemctl is-active --quiet ${NODE_SERVICE_NAME}.service; then STATUS_MESSAGE="${C_GREEN}Активен${C_RESET}"; else STATUS_MESSAGE="${C_RED}Неактивен${C_RESET}"; fi
        return
    fi

    if [ "$DEPLOY_MODE_FROM_ENV" == "docker" ]; then
        INSTALL_TYPE="АГЕНТ (Docker)"
        if command -v docker &> /dev/null && docker ps --format '{{.Names}}' | grep -Fxq "tg-bot-$(read_env_value INSTALL_MODE)"; then STATUS_MESSAGE="${C_GREEN}Docker OK${C_RESET}"; else STATUS_MESSAGE="${C_RED}Docker Stop${C_RESET}"; fi
    else
        INSTALL_TYPE="АГЕНТ (Systemd)"
        if systemctl is-active --quiet ${SERVICE_NAME}.service; then STATUS_MESSAGE="${C_GREEN}Systemd OK${C_RESET}"; else STATUS_MESSAGE="${C_RED}Systemd Stop${C_RESET}"; fi
    fi
}

nginx_check() {
    local output
    output=$(sudo nginx -t 2>&1) || { printf '%s\n' "${output}" >&2; return 1; }
}

# Validates host, expiration, and key-certificate matching.
tls_pair_valid() {
    local cert="$1" key="$2" seconds="$3" check_flag="-checkhost" cert_hash key_hash
    command -v openssl >/dev/null 2>&1 || return 1
    sudo test -s "${cert}" && sudo test -s "${key}" || return 1
    sudo openssl x509 -noout -checkend "${seconds}" -in "${cert}" >/dev/null 2>&1 || return 1
    if [ "${TLS_KIND}" == "ip" ]; then check_flag="-checkip"; fi
    sudo openssl x509 -noout "${check_flag}" "${TLS_HOST}" -in "${cert}" 2>/dev/null | grep -q "does match" || return 1
    cert_hash=$(sudo openssl x509 -noout -pubkey -in "${cert}" 2>/dev/null | openssl sha256) || return 1
    key_hash=$(sudo openssl pkey -pubout -in "${key}" 2>/dev/null | openssl sha256) || return 1
    [ -n "${cert_hash}" ] && [ "${cert_hash}" == "${key_hash}" ]
}

# Searches for a ready pair in Nginx configuration (including custom and Cloudflare certificates) and in Certbot.
tls_find_certificate() {
    local min_seconds="$1" pair cert key
    local candidates=()
    mapfile -t candidates < <(
        sudo nginx -T 2>/dev/null | "${PYTHON_BIN}" "${BOT_INSTALL_PATH}/core/tls_config.py" find-nginx-cert "${TLS_HOST}" 2>/dev/null
        printf '/etc/letsencrypt/live/%s/fullchain.pem\t/etc/letsencrypt/live/%s/privkey.pem\n' "${TLS_CERT_NAME}" "${TLS_CERT_NAME}"
    )
    for pair in "${candidates[@]}"; do
        cert="${pair%%$'\t'*}"
        key="${pair#*$'\t'}"
        if tls_pair_valid "${cert}" "${key}" "${min_seconds}"; then
            TLS_CERT_FILE="${cert}"
            TLS_KEY_FILE="${key}"
            return 0
        fi
    done
    return 1
}

setup_nginx_proxy() {
    local helper="${BOT_INSTALL_PATH}/core/tls_config.py"
    local parsed=()
    local tls_info=""
    local min_valid=86400

    echo -e "\n${C_CYAN}🔒 Настройка HTTPS${C_RESET}"
    tls_info=$("${PYTHON_BIN}" "${helper}" parse-url "${WEB_PUBLIC_URL}") || {
        msg_error "Некорректный HTTPS-адрес: ${WEB_PUBLIC_URL}"
        return 1
    }
    mapfile -t parsed <<< "${tls_info}"
    TLS_KIND="${parsed[0]}"
    TLS_HOST="${parsed[1]}"
    HTTPS_PORT="${parsed[2]}"
    TLS_CERT_NAME="${parsed[3]}"
    TLS_SITE_NAME="${parsed[3]}"
    remember_tls_sites || return 1
    HTTPS_DOMAIN="${TLS_HOST}"
    TLS_CERT_FILE=""
    TLS_KEY_FILE=""
    if [ "${TLS_KIND}" == "ip" ]; then min_valid=21600; fi

    run_with_spinner "Установка Nginx" sudo apt-get install -y -q nginx || return 1
    if tls_find_certificate "${min_valid}"; then
        msg_info "Использую уже установленный сертификат: ${TLS_CERT_FILE}"
    else
        issue_certbot_certificate || return 1
    fi
    write_nginx_site
}

issue_certbot_certificate() {
    local helper="${BOT_INSTALL_PATH}/core/tls_config.py"
    local webroot="/var/www/tgbot-acme"
    local certbot_cmd="$(command -v certbot 2>/dev/null || true)"
    local acme_conf="/etc/nginx/sites-available/tgbot-acme.conf"
    local acme_link="/etc/nginx/sites-enabled/tgbot-acme.conf"

    if [ -z "${certbot_cmd}" ]; then
        run_with_spinner "Установка Certbot" sudo apt-get install -y -q certbot || return 1
        certbot_cmd="$(command -v certbot 2>/dev/null || true)"
    fi

    if [ "${TLS_KIND}" == "ip" ] && ! "${certbot_cmd}" --help all 2>/dev/null | grep -q -- "--ip-address"; then
        run_with_spinner "Установка Certbot для сертификата по IP" sudo apt-get install -y -q snapd || return 1
        run_with_spinner "Активация snapd" sudo systemctl enable --now snapd.socket || return 1
        if ! sudo snap list certbot >/dev/null 2>&1; then
            run_with_spinner "Установка актуального Certbot" sudo snap install certbot --classic
        fi
        certbot_cmd="/snap/bin/certbot"
        if ! "${certbot_cmd}" --help all 2>/dev/null | grep -q -- "--ip-address"; then
            msg_error "Нужен Certbot с поддержкой --ip-address (версия 5.8 или новее)."
            return 1
        fi
    fi

    if [ -z "${certbot_cmd}" ]; then
        msg_error "Certbot не найден."
        return 1
    fi

    sudo mkdir -p "${webroot}/.well-known/acme-challenge" /etc/nginx/sites-available /etc/nginx/sites-enabled
    sudo tee "${acme_conf}" >/dev/null <<EOF
server {
    listen 80;
    server_name ${TLS_HOST};
    location ^~ /.well-known/acme-challenge/ {
        root ${webroot};
        default_type text/plain;
        add_header Cache-Control "no-store" always;
    }
    location ~ ^/api/(agent/https|node/bootstrap|heartbeat)$ {
        proxy_pass http://127.0.0.1:${WEB_PORT};
        proxy_set_header Host ${TLS_HOST};
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }
    location / { return 404; }
}
EOF
    sudo ln -sfn "${acme_conf}" "${acme_link}"
    if ! nginx_check; then
        sudo rm -f "${acme_link}" "${acme_conf}"
        return 1
    fi
    if systemctl is-active --quiet nginx; then sudo systemctl reload nginx; else sudo systemctl start nginx; fi
    allow_panel_port 80 || return 1

    local probe_name="tgbot-acme-probe-$$-${RANDOM}"
    local probe_file="${webroot}/.well-known/acme-challenge/${probe_name}"
    local local_probe=""
    printf '%s' "${probe_name}" | sudo tee "${probe_file}" >/dev/null
    local_probe=$(curl -fsS --connect-timeout 3 --max-time 8 \
        --resolve "${TLS_HOST}:80:127.0.0.1" \
        "http://${TLS_HOST}/.well-known/acme-challenge/${probe_name}" 2>/dev/null) || true
    sudo rm -f "${probe_file}"
    if [ "${local_probe}" != "${probe_name}" ]; then
        sudo rm -f "${acme_link}" "${acme_conf}"
        nginx_check && sudo systemctl reload nginx
        msg_error "Nginx не отдает проверочный файл Let's Encrypt для ${TLS_HOST}: возможно, порт 80 обслуживает другой сайт."
        return 1
    fi

    local certbot_args=()
    local certbot_log="/tmp/${SERVICE_NAME}_certbot.log"
    local certbot_pid=0
    local certbot_rc=0
    mapfile -d '' -t certbot_args < <(
        "${PYTHON_BIN}" "${helper}" certbot-args "${TLS_HOST}" "${HTTPS_EMAIL}" "${certbot_cmd}" "${webroot}"
    )
    run_logged "${certbot_log}" overwrite sudo "${certbot_args[@]}" &
    certbot_pid=$!
    spinner "${certbot_pid}" "Получение сертификата Let's Encrypt"
    wait "${certbot_pid}" || certbot_rc=$?
    echo -ne "\033[2K\r"
    cat "${certbot_log}" >> "/tmp/${SERVICE_NAME}_install.log"
    if [ "${certbot_rc}" -ne 0 ]; then
        sudo rm -f "${acme_link}" "${acme_conf}"
        nginx_check && sudo systemctl reload nginx
        if grep -q "too many certificates" "${certbot_log}"; then
            msg_warning "Let's Encrypt временно ограничил выпуск сертификатов для ${TLS_HOST}; повтор возможен после $(grep -o 'retry after [0-9-]* [0-9:]* UTC' "${certbot_log}" | head -n 1 | cut -d' ' -f3-)."
        elif grep -qiE "unauthorized|timeout|connection|rejected|NXDOMAIN" "${certbot_log}"; then
            msg_warning "Let's Encrypt не смог проверить ${TLS_HOST}: проверьте DNS, доступность порта 80 и чтобы CDN (например Cloudflare) не блокировал путь /.well-known/acme-challenge/."
        else
            msg_warning "Не удалось выпустить сертификат. Подробности: /var/log/letsencrypt/letsencrypt.log"
        fi
        if tls_find_certificate 3600; then
            msg_info "Использую уже установленный сертификат: ${TLS_CERT_FILE}"
            return 0
        fi
        msg_error "Сертификат не получен. Текущая HTTPS-настройка не изменена."
        return 1
    fi
    CERTBOT_CMD="${certbot_cmd}"

    local cert_dir="/etc/letsencrypt/live/${TLS_CERT_NAME}"
    if [ ! -s "${cert_dir}/fullchain.pem" ] || [ ! -s "${cert_dir}/privkey.pem" ]; then
        local certbot_report=""
        local lineage_name=""
        local lineage_domains=""
        local lineage_cert=""
        local lineage_key=""
        local fallback_cert_dir=""
        local fallback_lineage=""
        certbot_report=$("${certbot_cmd}" certificates 2>&1 || true)
        while IFS= read -r line; do
            case "$line" in
                *"Certificate Name:"*)
                    lineage_name="${line#*: }"
                    lineage_domains=""
                    lineage_cert=""
                    lineage_key=""
                    ;;
                *"Domains:"*) lineage_domains="${line#*: }" ;;
                *"Certificate Path:"*) lineage_cert="${line#*: }" ;;
                *"Private Key Path:"*)
                    lineage_key="${line#*: }"
                    if [[ " ${lineage_domains} " == *" ${TLS_HOST} "* ]] && \
                        [ -s "${lineage_cert}" ] && [ -s "${lineage_key}" ]; then
                        if [ "${lineage_name}" == "${TLS_CERT_NAME}" ]; then
                            fallback_cert_dir="$(dirname "${lineage_cert}")"
                            fallback_lineage="${lineage_name}"
                            break
                        elif [ -z "${fallback_cert_dir}" ]; then
                            fallback_cert_dir="$(dirname "${lineage_cert}")"
                            fallback_lineage="${lineage_name}"
                        fi
                    fi
                    ;;
            esac
        done <<< "${certbot_report}"

        if [ -n "${fallback_cert_dir}" ]; then
            cert_dir="${fallback_cert_dir}"
            TLS_CERT_NAME="${fallback_lineage}"
        else
            msg_error "Сертификат выпущен, но файлы для ${TLS_HOST} не найдены (см. ${certbot_cmd} certificates)."
            return 1
        fi
    fi
    TLS_CERT_FILE="${cert_dir}/fullchain.pem"
    TLS_KEY_FILE="${cert_dir}/privkey.pem"
}

write_nginx_site() {
    local webroot="/var/www/tgbot-acme"
    local acme_conf="/etc/nginx/sites-available/tgbot-acme.conf"
    local acme_link="/etc/nginx/sites-enabled/tgbot-acme.conf"
    local final_conf=""
    local final_link=""
    local old_conf=""
    local old_backup=""
    local stale=""

    final_conf="/etc/nginx/sites-available/tgbot-panel-${TLS_SITE_NAME}.conf"
    final_link="/etc/nginx/sites-enabled/tgbot-panel-${TLS_SITE_NAME}.conf"
    old_conf="/etc/nginx/sites-available/${TLS_HOST}"
    old_backup="${old_conf}.tgbot-migration-backup"
    if [ "${old_conf}" != "${final_conf}" ] && [ -f "${old_conf}" ] && grep -q "proxy_pass http://127.0.0.1:" "${old_conf}"; then
        if [ -L "/etc/nginx/sites-enabled/${TLS_HOST}" ]; then sudo rm -f "/etc/nginx/sites-enabled/${TLS_HOST}"; fi
        sudo mv "${old_conf}" "${old_backup}"
    fi

    sudo tee "${final_conf}" >/dev/null <<EOF
server {
    listen 80;
    server_name ${TLS_HOST};
    location ^~ /.well-known/acme-challenge/ {
        root ${webroot};
        default_type text/plain;
    }
    location ~ ^/api/(agent/https|node/bootstrap|heartbeat)$ {
        proxy_pass http://127.0.0.1:${WEB_PORT};
        proxy_set_header Host ${TLS_HOST};
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }
    location / { return 301 ${WEB_PUBLIC_URL}\$request_uri; }
}

server {
    listen ${HTTPS_PORT} ssl http2;
    server_name ${TLS_HOST};
    client_max_body_size 50m;
    ssl_certificate ${TLS_CERT_FILE};
    ssl_certificate_key ${TLS_KEY_FILE};
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers HIGH:!aNULL:!MD5:!RC4;
    ssl_prefer_server_ciphers on;
    ssl_session_cache shared:SSL:10m;
    ssl_session_timeout 10m;
    add_header Strict-Transport-Security "max-age=31536000" always;
    add_header X-Content-Type-Options nosniff always;
    add_header X-Frame-Options DENY always;
    add_header Referrer-Policy strict-origin-when-cross-origin always;
    access_log /var/log/nginx/tgbot-panel_access.log;
    error_log /var/log/nginx/tgbot-panel_error.log;
    location / {
        proxy_pass http://127.0.0.1:${WEB_PORT};
        proxy_http_version 1.1;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host ${TLS_HOST};
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_read_timeout 86400;
        proxy_send_timeout 86400;
    }
}
EOF
    sudo ln -sfn "${final_conf}" "${final_link}"
    if ! nginx_check; then
        sudo rm -f "${final_link}" "${final_conf}"
        if [ -f "${old_backup}" ]; then sudo mv "${old_backup}" "${old_conf}"; sudo ln -sfn "${old_conf}" "/etc/nginx/sites-enabled/${TLS_HOST}"; fi
        sudo rm -f "${acme_link}" "${acme_conf}"
        nginx_check && sudo systemctl reload nginx
        msg_error "Новая настройка Nginx не прошла проверку; восстановлена предыдущая."
        return 1
    fi

    sudo rm -f "${acme_link}" "${acme_conf}"
    for stale in /etc/nginx/sites-available/tgbot-panel-*.conf; do
        if [ -f "${stale}" ] && [ "${stale}" != "${final_conf}" ] && grep -q "server_name ${TLS_HOST};" "${stale}"; then
            sudo rm -f "${stale}" "/etc/nginx/sites-enabled/$(basename "${stale}")"
        fi
    done
    if [ -n "${WEB_DOMAIN}" ] && [ "${WEB_DOMAIN}" != "${TLS_HOST}" ]; then
        local previous_domain_conf="/etc/nginx/sites-available/${WEB_DOMAIN}"
        if [ -f "${previous_domain_conf}" ] && grep -q "proxy_pass http://127.0.0.1:" "${previous_domain_conf}"; then
            sudo rm -f "/etc/nginx/sites-enabled/${WEB_DOMAIN}" "${previous_domain_conf}"
        fi
    fi
    sudo systemctl reload nginx || return 1
    if [ -f "${old_backup}" ]; then sudo rm -f "${old_backup}"; fi
    allow_panel_port "$HTTPS_PORT" || return 1

    local certbot_cmd="${CERTBOT_CMD:-$(command -v certbot 2>/dev/null || true)}"
    if [ "${TLS_KIND}" == "ip" ] && [ -x /snap/bin/certbot ]; then certbot_cmd="/snap/bin/certbot"; fi
    # External certificates (not from /etc/letsencrypt) are renewed by their owner.
    if [[ "${TLS_CERT_FILE}" == /etc/letsencrypt/live/* ]] && [ -n "${certbot_cmd}" ]; then
        sudo mkdir -p /etc/letsencrypt/renewal-hooks/deploy
        sudo tee /etc/letsencrypt/renewal-hooks/deploy/50-tgbot-nginx-reload >/dev/null <<'EOF'
#!/bin/sh
systemctl reload nginx
EOF
        sudo chmod 755 /etc/letsencrypt/renewal-hooks/deploy/50-tgbot-nginx-reload
        sudo tee /etc/systemd/system/tgbot-certbot-renew.service >/dev/null <<EOF
[Unit]
Description=Renew tgbot HTTPS certificates

[Service]
Type=oneshot
ExecStart=${certbot_cmd} renew --cert-name $(basename "$(dirname "${TLS_CERT_FILE}")") --quiet
EOF
        sudo tee /etc/systemd/system/tgbot-certbot-renew.timer >/dev/null <<'EOF'
[Unit]
Description=Check tgbot certificates for renewal hourly

[Timer]
OnCalendar=hourly
Persistent=true
RandomizedDelaySec=300

[Install]
WantedBy=timers.target
EOF
        sudo systemctl daemon-reload
        if run_with_spinner "Настройка автопродления сертификатов" sudo systemctl enable --now tgbot-certbot-renew.timer; then
            msg_info "✓ Таймер автопродления сертификатов активирован"
        fi
    fi
    echo -e "Веб-панель доступна: ${WEB_PUBLIC_URL}/"
}

common_install_steps() {
    echo "" > /tmp/${SERVICE_NAME}_install.log
    msg_info "1. Обновление системы..."
    
    run_with_spinner "Обновление списков пакетов (apt update)" sudo apt-get update -y -q
    run_with_spinner "Установка пакетов" sudo apt-get install -y -q -o Dpkg::Options::="--force-confdef" -o Dpkg::Options::="--force-confold" python3 python3-pip python3-venv git curl wget sudo
}

setup_repo_and_dirs() {
    local owner_user=$1; if [ -z "$owner_user" ]; then owner_user="root"; fi
    local staging_path="${BOT_INSTALL_PATH}.staging.$$"
    local previous_path="${BOT_INSTALL_PATH}.previous.$$"
    msg_info "Подготовка файлов (Ветка: ${GIT_BRANCH})..."
    if [ -f "${ENV_FILE}" ]; then
        sudo install -m 600 "${ENV_FILE}" "${ENV_BACKUP_FILE}" || return 1
    fi
    if [ -z "$DATA_ENCRYPTION_KEY" ] && [ -f "${LEGACY_SECURITY_KEY_FILE}" ]; then
        DATA_ENCRYPTION_KEY=$(tr -d '\r\n' < "${LEGACY_SECURITY_KEY_FILE}")
        export DATA_ENCRYPTION_KEY
        msg_info "Найден legacy security.key. Ключ будет перенесен в .env."
    fi
    sudo rm -rf "${staging_path}" "${previous_path}"
    
    clone_or_reuse_repo() {
        local target="$1"
        for attempt in 1 2 3; do
            if run_logged "/tmp/${SERVICE_NAME}_install.log" append sudo git clone --depth 1 --branch "${GIT_BRANCH}" "${GITHUB_REPO_URL}" "${target}"; then
                return 0
            fi
            sudo rm -rf "${target}"
            sleep 2
        done

        return 1
    }

    if ! run_with_spinner "Клонирование репозитория" clone_or_reuse_repo "${staging_path}"; then
        sudo rm -rf "${staging_path}"
        return 1
    fi

    sudo mkdir -p "${staging_path}/logs/bot" "${staging_path}/logs/watchdog" "${staging_path}/logs/node" "${staging_path}/config"
    if [ -d "${BOT_INSTALL_PATH}" ]; then
        local state_dir
        for state_dir in config logs custom modules/custom core/web/custom core/templates/custom migrations certbot-venv .backups .backup; do
            if [ -d "${BOT_INSTALL_PATH}/${state_dir}" ]; then
                sudo mkdir -p "${staging_path}/${state_dir}"
                if ! sudo cp -a "${BOT_INSTALL_PATH}/${state_dir}/." "${staging_path}/${state_dir}/"; then
                    sudo rm -rf "${staging_path}"
                    return 1
                fi
            fi
        done
        if [ -f "${BOT_INSTALL_PATH}/installstate" ]; then
            sudo cp -a "${BOT_INSTALL_PATH}/installstate" "${staging_path}/installstate"
        fi
    fi
    if [ -f "$ENV_FILE" ] && [ -f "${ENV_BACKUP_FILE}" ]; then
        sudo install -m 600 "${ENV_BACKUP_FILE}" "${staging_path}/.env" || return 1
    fi

    local live_path="${BOT_INSTALL_PATH}"
    if [ "${FORCE_NODE_MODE:-no}" = "yes" ]; then
        # Keep a shallow Git checkout of the client so it can apply a confirmed revision later.
        if [ -d "${staging_path}/.git" ] && ! sudo git -C "${staging_path}" sparse-checkout set --no-cone \
            '/node/' '/scripts/runtime_guard.py' '/network_validation.py' '/docs/CHANGELOG.md' '/README.md' '/.gitignore'; then
            sudo rm -rf "${staging_path}"
            return 1
        fi
    else
        BOT_INSTALL_PATH="${staging_path}"
        if ! download_vendor_assets "${live_path}/core/static/vendor"; then
            BOT_INSTALL_PATH="${live_path}"
            sudo rm -rf "${staging_path}"
            return 1
        fi
        BOT_INSTALL_PATH="${live_path}"
    fi
    sudo chown -hR "${owner_user}:${owner_user}" "${staging_path}" || return 1

    if [ -d "${BOT_INSTALL_PATH}" ]; then
        if ! sudo mv "${BOT_INSTALL_PATH}" "${previous_path}"; then
            sudo rm -rf "${staging_path}"
            return 1
        fi
    fi
    if ! sudo mv "${staging_path}" "${BOT_INSTALL_PATH}"; then
        if [ -d "${previous_path}" ]; then sudo mv "${previous_path}" "${BOT_INSTALL_PATH}"; fi
        sudo rm -rf "${staging_path}"
        return 1
    fi
    sudo rm -rf "${previous_path}"
}

vendor_asset_valid() {
    local file="$1" asset="$2"
    [ -f "$file" ] && [ -s "$file" ] || return 1
    case "$asset" in
        *.woff2) [ "$(head -c 4 "$file")" = wOF2 ] ;;
        *.js|*.css) LC_ALL=C grep -q '[{}]' "$file" && ! LC_ALL=C grep -qiE '^[[:space:]]*<(!doctype|html|head|body)' "$file" ;;
    esac
}

download_vendor_assets() (
    # Keep the repository-patched Telegram auth scripts out of the download list.
    local vendor_dir="$BOT_INSTALL_PATH/core/static/vendor" previous="${1:-}"
    local asset source url tmp
    local -a urls
    sudo mkdir -p "$vendor_dir" || return 1
    local work
    work=$(sudo mktemp -d "$vendor_dir/.download.XXXXXX") || return 1
    trap 'sudo rm -rf -- "$work"' EXIT
    sudo chmod 755 "$work" || return 1
    tmp="$work/asset"
    msg_info "Обновление зависимостей WebUI..."
    while read -r asset source; do
        case "$source" in
            https://*) urls=("$source") ;;
            *) urls=("https://cdn.jsdelivr.net/npm/$source" "https://fastly.jsdelivr.net/npm/$source" "https://unpkg.com/$source") ;;
        esac
        for url in "${urls[@]}"; do
            sudo rm -f -- "$tmp" || return 1
            if run_logged "/tmp/${SERVICE_NAME}_install.log" append sudo curl -fsSL --proto '=https' --connect-timeout 5 --max-time 15 \
                -o "$tmp" "$url" && vendor_asset_valid "$tmp" "$asset"; then
                sudo chmod 644 "$tmp" || return 1
                sudo mv -f -- "$tmp" "$vendor_dir/$asset" || return 1
                continue 2
            fi
        done
        if [ -n "$previous" ] && vendor_asset_valid "$previous/$asset" "$asset"; then
            sudo install -m 644 "$previous/$asset" "$tmp" && sudo mv -f -- "$tmp" "$vendor_dir/$asset" || return 1
        elif ! vendor_asset_valid "$vendor_dir/$asset" "$asset"; then
            msg_error "Не удалось скачать зависимость, нет пригодной локальной копии: $asset"
            return 1
        fi
        msg_warning "Загрузка недоступна, используется локальная копия: $asset"
    done <<'WEBUI_ASSETS'
chart.js chart.js@latest/dist/chart.umd.min.js
chartjs-plugin-zoom.min.js chartjs-plugin-zoom@latest/dist/chartjs-plugin-zoom.min.js
crypto-js.min.js crypto-js@latest/crypto-js.min.js
dompurify.min.js dompurify@latest/dist/purify.min.js
sortable.min.js sortablejs@latest/Sortable.min.js
telegram-web-app.js https://telegram.org/js/telegram-web-app.js
TwemojiCountryFlags.woff2 country-flag-emoji-polyfill@latest/dist/TwemojiCountryFlags.woff2
xterm.js @xterm/xterm@latest/lib/xterm.js
xterm.css @xterm/xterm@latest/css/xterm.css
xterm-addon-fit.js @xterm/addon-fit@latest/lib/addon-fit.js
xterm-addon-web-links.js @xterm/addon-web-links@latest/lib/addon-web-links.js
WEBUI_ASSETS
)

# Preserve the installed assets across git reset until all downloads have finished.
reset_and_refresh_vendor() (
    local backup target="$1"
    shift
    backup=$(mktemp -d) || return 1
    trap 'sudo rm -rf -- "$backup"' EXIT
    if [ -d "$BOT_INSTALL_PATH/core/static/vendor" ]; then
        sudo cp -R "$BOT_INSTALL_PATH/core/static/vendor" "$backup/vendor" || return 1
    fi
    run_with_spinner "Сброс изменений Git (reset)" "$@" git reset --hard "$target" || return 1
    download_vendor_assets "$backup/vendor"
)

load_cached_env() {
    local env_file="${ENV_FILE}"


    if [ -f "$env_file" ]; then
        get_env_val() { grep -m 1 "^$1=" "$env_file" | cut -d'=' -f2- | sed 's/^"//;s/"$//' | sed "s/^'//;s/'$//"; }
        if [ -z "$DATA_ENCRYPTION_KEY" ] && ! is_node_context; then
            DATA_ENCRYPTION_KEY=$(get_env_val "DATA_ENCRYPTION_KEY")
        fi
        echo -e "${C_YELLOW}⚠️  Обнаружена сохраненная конфигурация.${C_RESET}"
        read -p "$(echo -e "${C_CYAN}❓ Восстановить настройки? (y/n) [y]: ${C_RESET}")" RESTORE_CHOICE
        RESTORE_CHOICE=${RESTORE_CHOICE:-y}

        if [[ "$RESTORE_CHOICE" =~ ^[Yy]$ ]]; then
            msg_info "Загружаю сохраненные данные..."
            [ -z "$T" ] && T=$(get_env_val "TG_BOT_TOKEN")
            [ -z "$A" ] && A=$(get_env_val "TG_ADMIN_ID")
            [ -z "$U" ] && U=$(get_env_val "TG_ADMIN_USERNAME")
            [ -z "$N" ] && N=$(get_env_val "TG_BOT_NAME")
            [ -z "$P" ] && P=$(get_env_val "WEB_SERVER_PORT")
            [ -z "$WEB_PUBLIC_URL" ] && WEB_PUBLIC_URL=$(get_env_val "WEB_PUBLIC_URL")
            [ -z "$WEB_DOMAIN" ] && WEB_DOMAIN=$(get_env_val "WEB_DOMAIN")
            [ -z "$HTTPS_PORT" ] && HTTPS_PORT=$(get_env_val "HTTPS_PORT")
            [ -z "$HTTPS_EMAIL" ] && HTTPS_EMAIL=$(get_env_val "HTTPS_EMAIL")
            [ -z "$WEB_TLS_MODE" ] && WEB_TLS_MODE=$(get_env_val "WEB_TLS_MODE")
            [ -z "$LEGACY_NODE_BRIDGE" ] && LEGACY_NODE_BRIDGE=$(get_env_val "LEGACY_NODE_BRIDGE")
            if [ -z "$LEGACY_NODE_BRIDGE" ]; then
                local old_host="$(get_env_val WEB_SERVER_HOST)"
                local old_deploy="$(get_env_val DEPLOY_MODE)"
                if [ "$old_deploy" != "docker" ] && [ "$old_host" == "0.0.0.0" ]; then
                    LEGACY_NODE_BRIDGE="true"
                else
                    LEGACY_NODE_BRIDGE="false"
                fi
            fi
            [ -z "$SENTRY_DSN" ] && SENTRY_DSN=$(get_env_val "SENTRY_DSN")
            [ -z "$DATA_ENCRYPTION_KEY" ] && DATA_ENCRYPTION_KEY=$(get_env_val "DATA_ENCRYPTION_KEY")
            if [ -z "$W" ]; then
                local val=$(get_env_val "ENABLE_WEB_UI")
                if [[ "$val" == "false" ]]; then W="n"; else W="y"; fi
            fi
            [ -z "$AGENT_URL" ] && AGENT_URL=$(get_env_val "AGENT_BASE_URL")
            [ -z "$NODE_TOKEN" ] && NODE_TOKEN=$(get_env_val "AGENT_TOKEN")

            if [ -z "$WEB_PUBLIC_URL" ] && [ -n "$WEB_DOMAIN" ]; then
                local legacy_port="${HTTPS_PORT:-}"
                local legacy_nginx="/etc/nginx/sites-available/${WEB_DOMAIN}"
                if [ -z "$legacy_port" ] && [ -f "$legacy_nginx" ]; then
                    legacy_port=$(grep -Eo 'listen[[:space:]]+[0-9]+[[:space:]]+ssl' "$legacy_nginx" | head -n 1 | grep -Eo '[0-9]+')
                fi
                HTTPS_PORT="${legacy_port:-8443}"
                WEB_PUBLIC_URL=$("${PYTHON_BIN}" "${BOT_INSTALL_PATH}/core/tls_config.py" build-url "$WEB_DOMAIN" "$HTTPS_PORT" 2>/dev/null || true)
            fi
        else
            msg_info "Восстановление пропущено."
        fi
    fi

    ensure_data_encryption_key
}

parse_tls_url() {
    local url="$1"
    local parsed=""
    parsed=$("${PYTHON_BIN}" "${BOT_INSTALL_PATH}/core/tls_config.py" parse-url "$url") || return 1
    mapfile -t TLS_URL_PARTS <<< "$parsed"
    [ "${#TLS_URL_PARTS[@]}" -eq 4 ] || return 1
    TLS_KIND="${TLS_URL_PARTS[0]}"
    HTTPS_DOMAIN="${TLS_URL_PARTS[1]}"
    HTTPS_PORT="${TLS_URL_PARTS[2]}"
    TLS_CERT_NAME="${TLS_URL_PARTS[3]}"
}

detect_public_ipv4() {
    curl -4fsS --connect-timeout 3 --max-time 8 https://api.ipify.org 2>/dev/null \
        || curl -4fsS --connect-timeout 3 --max-time 8 https://ipinfo.io/ip 2>/dev/null \
        || true
}

read_env_value() {
    local key="$1"
    local file="${2:-${ENV_FILE}}"
    if [ ! -f "$file" ]; then return 0; fi
    grep -m 1 "^${key}=" "$file" | cut -d'=' -f2- | sed 's/^"//;s/"$//;s/^'"'"'//;s/'"'"'$//'
}

write_env_value() {
    "${PYTHON_BIN}" - "${ENV_FILE}" "$1" "$2" <<'PY'
import os
import sys
import tempfile

path, key, value = sys.argv[1:]
value = value.replace("\r", "").replace("\n", "")
with open(path, "r", encoding="utf-8") as source:
    lines = source.readlines()
replacement = f'{key}="{value}"\n'
updated = False
result = []
for line in lines:
    if line.startswith(f"{key}="):
        if not updated:
            result.append(replacement)
            updated = True
    else:
        result.append(line)
if not updated:
    if result and not result[-1].endswith("\n"):
        result[-1] += "\n"
    result.append(replacement)
fd, temporary = tempfile.mkstemp(prefix=".env.", dir=os.path.dirname(path))
try:
    with os.fdopen(fd, "w", encoding="utf-8") as destination:
        destination.writelines(result)
    os.chmod(temporary, 0o600)
    os.replace(temporary, path)
finally:
    if os.path.exists(temporary):
        os.unlink(temporary)
PY
}

migrate_web_https() {
    local web_enabled="$(read_env_value ENABLE_WEB_UI)"
    [ "$web_enabled" == "false" ] && return 0

    WEB_PUBLIC_URL="$(read_env_value WEB_PUBLIC_URL)"
    WEB_TLS_MODE="$(read_env_value WEB_TLS_MODE)"
    HTTPS_EMAIL="$(read_env_value HTTPS_EMAIL)"
    HTTPS_PORT="$(read_env_value HTTPS_PORT)"
    WEB_DOMAIN="$(read_env_value WEB_DOMAIN)"
    WEB_PORT="$(read_env_value WEB_SERVER_PORT)"
    WEB_PORT="${WEB_PORT:-8080}"
    local deploy_mode="$(read_env_value DEPLOY_MODE)"
    local legacy_host="$(read_env_value WEB_SERVER_HOST)"
    SETUP_HTTPS="false"

    if [ -z "$WEB_PUBLIC_URL" ] && [ -n "$WEB_DOMAIN" ]; then
        local previous_site="/etc/nginx/sites-available/${WEB_DOMAIN}"
        if [ -z "$HTTPS_PORT" ] && [ -f "$previous_site" ]; then
            HTTPS_PORT=$(grep -Eo 'listen[[:space:]]+[0-9]+[[:space:]]+ssl' "$previous_site" | head -n 1 | grep -Eo '[0-9]+')
        fi
        HTTPS_PORT="${HTTPS_PORT:-8443}"
        WEB_PUBLIC_URL=$("${PYTHON_BIN}" "${BOT_INSTALL_PATH}/core/tls_config.py" build-url "$WEB_DOMAIN" "$HTTPS_PORT") || return 1
        WEB_TLS_MODE="managed"
    fi

    if [ -n "$WEB_PUBLIC_URL" ] && parse_tls_url "$WEB_PUBLIC_URL"; then
        if [ "$WEB_TLS_MODE" == "managed" ] || \
            [ -f "/etc/nginx/sites-available/tgbot-panel-${TLS_CERT_NAME}.conf" ] || \
            { [ -n "$WEB_DOMAIN" ] && [ -f "/etc/nginx/sites-available/${WEB_DOMAIN}" ]; }; then
            SETUP_HTTPS="true"
            WEB_TLS_MODE="managed"
        else
            WEB_TLS_MODE="external"
        fi
    else
        local detected_ip="$(detect_public_ipv4)"
        read -p "Публичный домен или IPv4 для HTTPS [${detected_ip:-обязателен}]: " TLS_IDENTIFIER
        TLS_IDENTIFIER="${TLS_IDENTIFIER:-$detected_ip}"
        if [ -z "$TLS_IDENTIFIER" ]; then
            msg_error "Не удалось определить публичный IPv4; задайте домен или IPv4 вручную."
            return 1
        fi
        HTTPS_PORT="${HTTPS_PORT:-443}"
        read -p "Внешний HTTPS порт [${HTTPS_PORT}]: " HP
        HTTPS_PORT="${HP:-$HTTPS_PORT}"
        WEB_PUBLIC_URL=$("${PYTHON_BIN}" "${BOT_INSTALL_PATH}/core/tls_config.py" build-url "$TLS_IDENTIFIER" "$HTTPS_PORT") || return 1
        parse_tls_url "$WEB_PUBLIC_URL" || return 1
        read -p "Управлять локальным Nginx/Certbot? (y/n) [y]: " H
        H="${H:-y}"
        if [[ "$H" =~ ^[Yy]$ ]]; then
            SETUP_HTTPS="true"
            WEB_TLS_MODE="managed"
        else
            WEB_TLS_MODE="external"
        fi
    fi

    write_env_value WEB_PUBLIC_URL "$WEB_PUBLIC_URL" || return 1
    write_env_value WEB_DOMAIN "$HTTPS_DOMAIN" || return 1
    write_env_value HTTPS_PORT "$HTTPS_PORT" || return 1
    write_env_value HTTPS_EMAIL "$HTTPS_EMAIL" || return 1
    write_env_value WEB_TLS_MODE "$WEB_TLS_MODE" || return 1

    if [ "$deploy_mode" != "docker" ] && [ "$legacy_host" == "0.0.0.0" ]; then
        write_env_value LEGACY_NODE_BRIDGE true || return 1
        msg_warning "Старые ноды временно остаются на HMAC-защищенном heartbeat bridge; обновите агенты и завершите миграцию через tgcp-bot tls finalize."
    else
        write_env_value LEGACY_NODE_BRIDGE false || return 1
    fi

    if [ "$SETUP_HTTPS" == "true" ]; then setup_nginx_proxy || return 1; fi
}

fetch_node_name_from_agent() {
    local agent_url="${1%/}"
    local node_token="$2"
    local response=""

    if [ -z "$agent_url" ] || [ -z "$node_token" ]; then
        return 0
    fi

    response=$(curl -fsS --connect-timeout 5 --max-time 10 -H "X-Node-Token: ${node_token}" "${agent_url}/api/node/bootstrap" 2>/dev/null) || return 0
    printf '%s' "$response" | "${PYTHON_BIN}" -c 'import json, sys; data = json.load(sys.stdin); print((data.get("node_name") or "").strip())' 2>/dev/null || true
}

resolve_node_name_defaults() {
    local current_name="$1"
    local current_mode="$2"
    local agent_url="$3"
    local node_token="$4"
    local resolved_name="$current_name"
    local resolved_mode="$current_mode"

    if [ -z "$resolved_name" ]; then
        resolved_name=$(fetch_node_name_from_agent "$agent_url" "$node_token")
        resolved_mode="agent"
    elif [ -z "$resolved_mode" ]; then
        resolved_mode="manual"
    fi

    printf '%s\n%s\n' "$resolved_name" "$resolved_mode"
}
cleanup_common_trash() {
    local root="$BOT_INSTALL_PATH" dir
    [ -n "$root" ] && [ "$root" != / ] && [ -d "$root" ] && [ ! -L "$root" ] || return 1

    # Limit removal to distribution files. Never sweep arbitrary user scripts or configuration.
    sudo rm -f -- "$root"/{requirements.in,.env.example,CONTRIBUTING.md,SECURITY.md,README.md,deploy.sh,deploy_en.sh} || return 1
    for dir in .github docs tests assets node; do
        [ -d "$root/$dir" ] && [ ! -L "$root/$dir" ] || continue
        if [ -d "$root/.git" ]; then
            local file
            while IFS= read -r -d '' file; do
                case "$file" in
                    assets/web_1.png|assets/bot_1.png) continue ;;
                    */*/*) [ ! -L "$root/${file%/*}" ] || continue ;;
                esac
                sudo rm -f -- "$root/$file" || return 1
            done < <(agent_git ls-files -z -- "$dir/")
        fi
        sudo find "$root/$dir" -depth -type d -empty -delete || return 1
    done
    # Leave venv, local extensions, logs, backups and state directories untouched.
    for dir in . core core/web modules scripts tests; do
        [ ! -L "$root/${dir%%/*}" ] && [ ! -L "$root/$dir" ] || continue
        [ -d "$root/$dir/__pycache__" ] && [ ! -L "$root/$dir/__pycache__" ] || continue
        sudo find "$root/$dir/__pycache__" -maxdepth 1 -type f -name '*.pyc' -delete || return 1
        sudo rmdir "$root/$dir/__pycache__" 2>/dev/null || :
    done
    return 0
}
cleanup_for_systemd() {
    local action_name=$1
    msg_info "Завершение ${action_name}..."
    cleanup_common_trash || return 1
    sudo rm -f -- "$BOT_INSTALL_PATH"/{Dockerfile,docker-compose.yml,.dockerignore}
}
cleanup_for_docker() {
    local action_name=$1
    msg_info "Завершение ${action_name}..."
    # Keep the host build context for Compose rebuilds, custom extensions and integrity checks.
    cleanup_common_trash
}
prepare_node_client() {
    # Keep only runtime sources in the self-updating checkout. Git must see a clean tree.
    mkdir client || return 1
    cp -a node network_validation.py docs README.md scripts .gitignore client/ || return 1
    mv .git client/ || return 1
    # Copies get new inodes; refresh the index so sparse-checkout may drop unchanged files.
    git -C client update-index -q --refresh || return 1
    git -C client sparse-checkout set --no-cone \
        '/node/' '!/node/requirements.in' '!/node/requirements.txt' \
        '!/node/Dockerfile' '!/node/compose.yml' '!/node/.dockerignore' \
        '/network_validation.py' '/docs/CHANGELOG.md' '/.gitignore' || return 1
}

cleanup_for_node() {
    (
        local backend=$1
        cd -- "$BOT_INSTALL_PATH" || return 1
        [ -f client/node/node.py ] && [ -d client/.git ] || return 0
        [ ! -L node ] && [ ! -L docs ] || return 1
        case "$backend" in
            systemd)
                rm -f -- node/Dockerfile node/requirements.txt README.md network_validation.py docs/CHANGELOG.md || return 1
                rmdir docs 2>/dev/null || :
                ;;
            docker) ;;  # Keep the Dockerfile and all COPY inputs for local rebuilds.
            *) return 1 ;;
        esac
        rm -f -- .gitignore node/.dockerignore node/compose.yml node/requirements.in || return 1
        local source
        for source in node/*.py; do
            if [ -f "$source" ] && cmp -s "$source" "client/$source"; then
                rm -f -- "$source" || return 1
            fi
        done
        rmdir node 2>/dev/null || :
    )
}

deploy_text() {
    if [ "$TARGET_LANG" = en ]; then printf '%s' "$2"; else printf '%s' "$1"; fi
}

compose_project() (
    cd "$BOT_INSTALL_PATH" || exit 1
    if docker compose version >/dev/null 2>&1; then
        docker compose "$@"
    else
        docker-compose "$@"
    fi
)

stop_existing_runtime() {
    local svc
    if [ -f "$ENV_FILE" ] && grep -Eq '^DEPLOY_MODE="?docker"?$' "$ENV_FILE"; then
        [ -f "$DOCKER_COMPOSE_FILE" ] || return 1
        compose_project down --remove-orphans || return 1
    fi
    for svc in "$SERVICE_NAME" "$WATCHDOG_SERVICE_NAME" "$NODE_SERVICE_NAME"; do
        [ -f "/etc/systemd/system/$svc.service" ] || continue
        systemctl stop "$svc" || return 1
        if systemctl is-active --quiet "$svc"; then return 1; fi
    done
}

retire_units() {
    local svc
    for svc in "$SERVICE_NAME" "$WATCHDOG_SERVICE_NAME" "$NODE_SERVICE_NAME"; do
        [ -f "/etc/systemd/system/$svc.service" ] || continue
        if grep -q '^\[Install\]' "/etc/systemd/system/$svc.service"; then
            systemctl disable "$svc" || return 1
        fi
        rm -f "/etc/systemd/system/$svc.service" || return 1
    done
    if [ -d /run/systemd/system ]; then systemctl daemon-reload || return 1; fi
}

check_deploy_space() {
    local used=0 available required docker_root docker_free
    if [ -d "$BOT_INSTALL_PATH" ]; then
        used=$(du -sk -- "$BOT_INSTALL_PATH") || return 1
        used=${used%%[[:space:]]*}
    fi
    available=$(df -Pk /opt | awk 'END {print $4}')
    [[ "$available" =~ ^[0-9]+$ && "$used" =~ ^[0-9]+$ ]] || return 1
    required=$((used + 65536))
    if [ "$1" = install ]; then required=$((2 * used + 262144)); fi
    if ((available < required)); then
        msg_error "$(deploy_text 'Недостаточно места в /opt. Требуется КиБ' 'Insufficient space in /opt. Required KiB'): $required"
        return 1
    fi
    if [ "$1" = docker ]; then
        docker_root=$(docker info --format '{{.DockerRootDir}}') || return 1
        [ -d "$docker_root" ] || return 1
        docker_free=$(df -Pk "$docker_root" | awk 'END {print $4}')
        if ((docker_free < 1048576)); then
            msg_error "$(deploy_text 'Для сборки Docker нужен минимум 1 ГиБ' 'Docker build requires at least 1 GiB free')"
            return 1
        fi
    fi
}

remember_file() {
    local file="$1"
    if [ -e "$file" ] || [ -L "$file" ]; then
        [ -e "$snapshot/host$file" ] || [ -L "$snapshot/host$file" ] || cp -a --parents "$file" "$snapshot/host/" || return 1
    fi
}

remember_tls_sites() {
    local site
    [ -n "$snapshot" ] || return 1
    touch "$snapshot/tls" || return 1
    for site in "$TLS_HOST" "$WEB_DOMAIN"; do
        [[ "$site" =~ ^[a-zA-Z0-9][a-zA-Z0-9.:-]*$ ]] || continue
        remember_file "/etc/nginx/sites-available/$site" || return 1
        remember_file "/etc/nginx/sites-enabled/$site" || return 1
    done
}

allow_panel_port() {
    local port="$1" rules
    command -v ufw >/dev/null 2>&1 || return 0
    [[ "$port" =~ ^[0-9]+$ ]] || return 1
    rules=$(LC_ALL=C ufw show added) || return 1
    if grep -Eq "^ufw allow ${port}(/tcp)?( |$)" <<< "$rules"; then return 0; fi
    ufw allow "$port/tcp" comment tgbot-panel >/dev/null || return 1
    printf '%s\n' "$port" >> "$snapshot/ports"
}

remove_panel_ports() {
    local port rules
    command -v ufw >/dev/null 2>&1 || return 0
    rules=$(LC_ALL=C ufw show added) || return 1
    while read -r port; do
        [[ "$port" =~ ^[0-9]+$ ]] || continue
        if grep -Eq "^ufw allow ${port}/tcp comment '?tgbot-panel'?$" <<< "$rules"; then
            ufw --force delete allow "$port/tcp" >/dev/null || return 1
        fi
    done
}

check_runtime() {
    local name="$1" backend="$2" i stamp previous="" stable=0 port
    port=$(read_env_value WEB_SERVER_PORT)
    for ((i=0; i<90; i++)); do
        if [ "$backend" = docker ]; then
            stamp=$(docker inspect -f '{{if .State.Running}}{{.State.StartedAt}}{{end}}' "$name" 2>/dev/null)
        else
            stamp=$(systemctl is-active --quiet "$name" && systemctl show "$name" -p MainPID --value)
        fi
        if [ -n "$stamp" ] && [ "$stamp" != 0 ] && [ "$stamp" = "$previous" ]; then
            stable=$((stable+1))
        else
            stable=0
        fi
        previous="$stamp"
        if ((stable >= 4)); then
            if [ "$name" = tg-node ]; then
                if [ ! -f "$BOT_INSTALL_PATH/client/node/node.py" ] || [ -s "$BOT_INSTALL_PATH/config/.node-ready" ]; then return 0; fi
                sleep 1
                continue
            fi
            if [ "$name" = tg-watchdog ] || [ "$(read_env_value ENABLE_WEB_UI)" = false ]; then return 0; fi
            curl -fsS --max-time 2 "http://127.0.0.1:${port:-8080}/" -o /dev/null 2>/dev/null && return 0
        fi
        sleep 1
    done
    msg_error "$(deploy_text 'Не удалось подтвердить запуск' 'Startup check failed'): $name"
    return 1
}

# Save the stopped application, SQLite sidecars, unit files and Docker image IDs.
snapshot_runtime() {
    local file name image
    mkdir -p "$snapshot/host" || return 1
    for file in /etc/systemd/system/{tg-bot,tg-node,tg-watchdog}.service /usr/local/bin/tgcp-bot "$ENV_BACKUP_FILE" \
        /etc/systemd/system/tgbot-certbot-renew.{timer,service} /etc/letsencrypt/renewal-hooks/deploy/50-tgbot-nginx-reload \
        /etc/nginx/sites-{available,enabled}/tgbot-{panel-*,acme}.conf; do
        remember_file "$file" || return 1
    done
    if [ -f "$DOCKER_COMPOSE_FILE" ] && [ -f "$ENV_FILE" ] && grep -Eq '^DEPLOY_MODE="?docker"?$' "$ENV_FILE"; then
        for name in tg-bot-root tg-bot-secure tg-node tg-watchdog; do
            image=$(docker inspect -f '{{.Image}} {{.Config.Image}}' "$name" 2>/dev/null) || continue
            echo "$image" >> "$snapshot/images" || return 1
        done
    fi
    if [ -f /etc/systemd/system/tgbot-certbot-renew.timer ] && systemctl is-active --quiet tgbot-certbot-renew.timer; then touch "$snapshot/timer-active" || return 1; fi
    for name in "$SERVICE_NAME" "$NODE_SERVICE_NAME"; do
        if [ -f "/etc/systemd/system/$name.service" ] && systemctl is-enabled --quiet "$name"; then
            touch "$snapshot/enabled-$name" || return 1
        fi
        if [ -f "/etc/systemd/system/$name.service" ] && systemctl is-active --quiet "$name"; then
            touch "$snapshot/active-$name" || return 1
        fi
    done
    stopped=yes
    stop_existing_runtime || return 1
    if [ -d "$BOT_INSTALL_PATH" ]; then
        cp -a --reflink=auto "$BOT_INSTALL_PATH" "$snapshot/app" || return 1
    fi
    ready=yes
}

restore_runtime() {
    local id tag svc
    cd / || return 1
    if [ "$ready" = yes ]; then
        if [ "$launch_attempted" = yes ]; then stop_existing_runtime || return 1; fi
        retire_units || return 1
        if [ -d "$BOT_INSTALL_PATH" ]; then mv "$BOT_INSTALL_PATH" "$snapshot/failed" || return 1; fi
        if [ -d "$snapshot/app" ]; then mv "$snapshot/app" "$BOT_INSTALL_PATH" || return 1; fi
        rm -f /usr/local/bin/tgcp-bot "$ENV_BACKUP_FILE" || return 1
        if [ -e "$snapshot/tls" ]; then
            if [ -f /etc/systemd/system/tgbot-certbot-renew.timer ]; then
                systemctl disable --now tgbot-certbot-renew.timer || return 1
            fi
            rm -f /etc/nginx/sites-{available,enabled}/tgbot-{panel-*,acme}.conf \
                /etc/systemd/system/tgbot-certbot-renew.{timer,service} /etc/letsencrypt/renewal-hooks/deploy/50-tgbot-nginx-reload || return 1
        fi
        local file
        while IFS= read -r -d '' file; do
            cp -a --remove-destination -- "$file" "${file#"$snapshot/host"}" || return 1
        done < <(find "$snapshot/host" \( -type f -o -type l \) -print0)
        if [ -d /run/systemd/system ]; then systemctl daemon-reload || return 1; fi
    fi
    if [ -f "$snapshot/ports" ]; then remove_panel_ports < "$snapshot/ports" || msg_warning UFW; fi
    if [ -f "$snapshot/tls" ]; then
        if [ -f "$snapshot/timer-active" ]; then systemctl enable --now tgbot-certbot-renew.timer || msg_warning Certbot; fi
        if systemctl is-active --quiet nginx; then nginx -t && systemctl reload nginx || msg_warning Nginx; fi
    fi
    if [ -f "$snapshot/images" ]; then
        while read -r id tag; do docker tag "$id" "$tag" || return 1; done < "$snapshot/images"
    fi
    if [ -f "$DOCKER_COMPOSE_FILE" ] && [ -f "$ENV_FILE" ] && grep -Eq '^DEPLOY_MODE="?docker"?$' "$ENV_FILE"; then
        compose_project up -d --no-build || return 1
        if grep -q '^MODE=node$' "$ENV_FILE"; then
            check_runtime "$NODE_SERVICE_NAME" docker || return 1
        else
            check_runtime "tg-bot-$(read_env_value INSTALL_MODE)" docker || return 1
        fi
    else
        for svc in "$SERVICE_NAME" "$NODE_SERVICE_NAME"; do
            [ -f "/etc/systemd/system/$svc.service" ] || continue
            if [ ! -f "$snapshot/active-$svc" ]; then
                if [ "$ready" = yes ] && [ -f "$snapshot/enabled-$svc" ]; then systemctl enable "$svc" || return 1; fi
                continue
            fi
            if [ "$svc" = "$NODE_SERVICE_NAME" ]; then rm -f "$BOT_INSTALL_PATH/config/.node-ready" || return 1; fi
            systemctl start "$svc" || return 1
            if [ -f "$snapshot/enabled-$svc" ]; then systemctl enable "$svc" || return 1; fi
            check_runtime "$svc" systemd || return 1
        done
    fi
}

finish_deploy() {
    local status=$?
    trap - EXIT INT TERM
    if [ "$status" -ne 0 ] && [ "$stopped" = yes ]; then
        msg_warning "$(deploy_text 'Ошибка установки. Восстановление из' 'Deployment failed. Restoring from') $snapshot"
        restore_runtime || msg_error "$(deploy_text 'Не удалось завершить восстановление' 'Recovery incomplete'): $snapshot"
    elif [ -n "$snapshot" ]; then
        rm -rf -- "$snapshot"
    fi
    exit "$status"
}

deploy_transaction() (
    local snapshot="" stopped=no ready=no launch_attempted=no
    exec 9>/run/tgbot-deploy.lock || exit 1
    flock -n 9 || { msg_error "$(deploy_text 'Установка уже выполняется' 'Deployment already in progress')"; exit 1; }
    cd / || exit 1
    [ ! -L "$BOT_INSTALL_PATH" ] && [ ! -L "$ENV_FILE" ] || exit 1
    if [ -f "$ENV_FILE" ] && [ "$1" != update_bot ]; then
        local role=agent
        grep -q '^MODE=node$' "$ENV_FILE" && role=node
        if { [ "$role" = node ] && [ "$1" != install_node_logic ]; } || { [ "$role" = agent ] && [ "$1" = install_node_logic ]; }; then
            msg_error "$(deploy_text 'Сначала удалите текущую установку с сохранением данных.' 'Remove the existing installation and preserve data first.')"
            exit 1
        fi
    fi
    check_deploy_space install || exit 1
    snapshot=$(mktemp -d /opt/.tgbot-rollback.XXXXXXXX) || exit 1
    trap finish_deploy EXIT
    trap 'exit 130' INT TERM
    if [ "$1" != update_bot ]; then
        snapshot_runtime || exit 1
        retire_units || exit 1
    fi
    "$@"
)

uninstall_bot() (
    local choice id tag snapshot="" stopped=no ready=no launch_attempted=no
    exec 9>/run/tgbot-deploy.lock || exit 1
    flock -n 9 || exit 1
    cd / || exit 1
    read -r -p "$(deploy_text 'Enter — сохранить данные, DELETE — полное удаление: ' 'Enter to preserve data, DELETE to purge: ')" choice || exit 1
    case "$choice" in ""|DELETE) ;; *) exit 1 ;; esac
    [ "$BOT_INSTALL_PATH" = /opt/tg-bot ] && [ ! -L "$BOT_INSTALL_PATH" ] || exit 1
    check_deploy_space removal || exit 1
    snapshot=$(mktemp -d /opt/tgbot-backup.XXXXXXXX) || exit 1
    trap finish_deploy EXIT
    trap 'exit 130' INT TERM
    snapshot_runtime || exit 1
    retire_units || exit 1
    if [ "$choice" = DELETE ]; then
        touch "$snapshot/tls" || exit 1
        rm -f /etc/letsencrypt/renewal-hooks/deploy/50-tgbot-nginx-reload || exit 1
        rm -f "$ENV_BACKUP_FILE" "$LEGACY_ENV_BACKUP_FILE" /etc/apt/apt.conf.d/99tgbot-noninteractive /etc/needrestart/conf.d/tgbot-noninteractive.conf || exit 1
        if [ -f /etc/systemd/system/tgbot-certbot-renew.timer ]; then
            systemctl disable --now tgbot-certbot-renew.timer || exit 1
            rm -f /etc/systemd/system/tgbot-certbot-renew.{timer,service} || exit 1
            systemctl daemon-reload || exit 1
        fi
        local site
        for site in /etc/nginx/sites-available/tgbot-panel-*.conf /etc/nginx/sites-available/tgbot-acme.conf; do
            [ -f "$site" ] || continue
            rm -f "/etc/nginx/sites-enabled/${site##*/}" "$site" || exit 1
        done
        if systemctl is-active --quiet nginx; then nginx -t && systemctl reload nginx || exit 1; fi
    fi
    rm -f /usr/local/bin/tgcp-bot || exit 1
    rm -rf -- "$BOT_INSTALL_PATH" || exit 1
    stopped=no
    trap - EXIT INT TERM
    if [ "$choice" = DELETE ]; then
        if command -v ufw >/dev/null 2>&1; then
            LC_ALL=C ufw show added | sed -nE "s|^ufw allow ([0-9]+)/tcp comment '?tgbot-panel'?$|\1|p" | remove_panel_ports || msg_warning UFW
        fi
        if [ -f "$snapshot/images" ]; then
            while read -r id tag; do
                case "$tag" in tg-bot-bot-root|tg-bot-bot-secure|tg-bot-watchdog|tg-bot-node)
                    docker image rm "$tag" >/dev/null 2>&1 || msg_warning "$tag" ;;
                esac
            done < "$snapshot/images"
        fi
        rm -rf -- "$snapshot" || exit 1
    else
        msg_info "$(deploy_text 'Копия сохранена' 'Backup saved'): $snapshot"
    fi
    if [ -f /var/lib/tgbot-deploy/service-uid ] && [ "$(id -u "$SERVICE_USER" 2>/dev/null)" = "$(cat /var/lib/tgbot-deploy/service-uid)" ]; then
        userdel "$SERVICE_USER" && rm -f /var/lib/tgbot-deploy/service-uid || msg_warning "$SERVICE_USER"
    fi
    msg_success "$(deploy_text 'Удалено.' 'Removed.')"
)

ensure_service_user() {
    if ! id "$SERVICE_USER" >/dev/null 2>&1; then
        useradd -r -U -s /bin/false -d "$BOT_INSTALL_PATH" "$SERVICE_USER" || return 1
        install -d -m 700 /var/lib/tgbot-deploy || return 1
        id -u "$SERVICE_USER" > /var/lib/tgbot-deploy/service-uid || return 1
    fi
}

run_aerich() (
    # Translate only known stdout messages. Keep stderr and the command's exit status.
    set -o pipefail
    "$@" | {
    pending=
    while true; do
        rc=0
        IFS= read -r -t 0.2 chunk || rc=$?
        if (( rc > 128 )); then
            # A timeout may split a line that is still arriving: keep reading it.
            # Flush only a prompt that has been waiting for input without a newline.
            if [ -n "$chunk" ]; then
                pending+=$chunk
            elif [ -n "$pending" ]; then
                printf '%s' "$pending"
                pending=
            fi
            continue
        fi
        line=$pending$chunk
        pending=
        if (( rc != 0 )); then
            printf '%s' "$line"
            break
        fi
        line=${line%$'\r'}
        case "$line" in
            "No changes detected") line="Структура базы данных не изменилась." ;;
            "No upgrade items found") line="Все обновления базы данных уже применены." ;;
            "Success creating migration file "*) line="Создан файл обновления базы данных: ${line#Success creating migration file }" ;;
            "Success upgrading to "*) line="Применено обновление базы данных: ${line#Success upgrading to }" ;;
            "Success creating app migration folder "*) line="Создан каталог миграций: ${line#Success creating app migration folder }" ;;
            "Success generating initial migration file for app "*) line="Создан файл начальной структуры базы данных." ;;
            "Success writing schemas to database "*) line="Созданы таблицы базы данных: ${line#Success writing schemas to database }" ;;
        esac
        printf '%s\n' "$line"
    done
    }
)

docker_migrate() {
    local service=$1
    if [ ! -d "$BOT_INSTALL_PATH/migrations/models" ]; then
        run_aerich compose_project run --rm --no-deps -T "$service" aerich -c aerich.ini init-db || return 1
    else
        run_aerich compose_project run --rm --no-deps -T "$service" aerich -c aerich.ini migrate --name update || return 1
        run_aerich compose_project run --rm --no-deps -T "$service" aerich -c aerich.ini upgrade || return 1
    fi
    compose_project run --rm --no-deps -T "$service" python migrate.py --lang "$TARGET_LANG" $MIGRATE_ARGS || return 1
}

get_country_code_by_ip() {
    local ext_ip=""
    local country=""
    local sypex_country=""
    local ipgeobase_country=""

    # Use strict overall timeout to avoid hanging on slow or blocked providers.
    ext_ip=$(curl -4fsS --connect-timeout 3 --max-time 8 https://api.ipify.org 2>/dev/null \
        || curl -4fsS --connect-timeout 3 --max-time 8 https://ipinfo.io/ip 2>/dev/null \
        || echo "")

    if [ -n "$ext_ip" ]; then
        country=$(curl -4fsS --connect-timeout 3 --max-time 8 "https://ipapi.co/${ext_ip}/country/" 2>/dev/null \
            || curl -4fsS --connect-timeout 3 --max-time 8 "http://ip-api.com/line/${ext_ip}?fields=countryCode" 2>/dev/null \
            || echo "")

        if [ -z "$country" ]; then
            # Russian geolocation providers as extra fallback.
            sypex_country=$(curl -4fsS --connect-timeout 3 --max-time 8 "https://api.sypexgeo.net/json/${ext_ip}" 2>/dev/null \
                | tr -d '\n' \
                | sed -n 's/.*"country"[^{]*{[^}]*"iso"[[:space:]]*:[[:space:]]*"\([A-Za-z][A-Za-z]\)".*/\1/p')

            if [ -n "$sypex_country" ]; then
                country="$sypex_country"
            else
                ipgeobase_country=$(curl -4fsS --connect-timeout 3 --max-time 8 "https://ipgeobase.ru:7020/geo?ip=${ext_ip}" 2>/dev/null \
                    | tr -d '\n' \
                    | sed -n 's:.*<country>\([A-Za-z][A-Za-z]\)</country>.*:\1:p')
                country="$ipgeobase_country"
            fi
        fi
    fi

    country=$(echo "$country" | tr -d '\r\n[:space:]' | tr '[:lower:]' '[:upper:]')
    echo "${country:0:2}"
}

install_extras() {
    if ! command -v fail2ban-client &> /dev/null; then
        msg_question "Fail2Ban не найден. Установить? (y/n): " I; if [[ "$I" =~ ^[Yy]$ ]]; then run_with_spinner "Установка Fail2ban" sudo apt-get install -y -q fail2ban; fi
    fi
    
    # Detect server location by external IP
    msg_info "Определение геолокации сервера..."
    SERVER_COUNTRY=$(get_country_code_by_ip)
    
    if [ "$SERVER_COUNTRY" == "RU" ]; then
        msg_info "Сервер находится в России - устанавливаем iperf3 для speedtest"
        if ! command -v iperf3 &> /dev/null; then
            run_with_spinner "Установка iperf3" sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -q iperf3
        else
            msg_success "iperf3 уже установлен"
        fi
        # Mark that we use iperf3 mode
        echo "RU" | sudo tee "${BOT_INSTALL_PATH}/config/.speedtest_mode" > /dev/null
    else
        msg_info "Сервер не в России - устанавливаем Ookla Speedtest CLI"
        
        if command -v speedtest &> /dev/null && speedtest --version 2>&1 | grep -q "Speedtest by Ookla"; then
            msg_success "Ookla Speedtest CLI уже установлен"
        else
            install_ookla_speedtest
        fi
        echo "OOKLA" | sudo tee "${BOT_INSTALL_PATH}/config/.speedtest_mode" > /dev/null
    fi
}

install_ookla_speedtest() {
    # Check if already installed and working
    if command -v speedtest &> /dev/null && speedtest --version 2>&1 | grep -q "Speedtest by Ookla"; then
        msg_success "Ookla Speedtest CLI уже установлен"
        return 0
    fi
    
    msg_info "Установка Ookla Speedtest CLI..."
    
    # Install curl if not present
    if ! command -v curl &> /dev/null; then
        run_with_spinner "Установка curl" sudo apt-get install -y -q curl
    fi
    
    # Add Ookla repository
    run_with_spinner "Добавление репозитория Ookla" bash -c 'curl -s https://packagecloud.io/install/repositories/ookla/speedtest-cli/script.deb.sh | sudo bash'
    
    # Fix for Ubuntu versions not supported by Ookla (remap to jammy)
    OOKLA_LIST="/etc/apt/sources.list.d/ookla_speedtest-cli.list"
    if [ -f "$OOKLA_LIST" ]; then
        local current_codename=""
        if [ -f /etc/os-release ]; then
            current_codename=$(. /etc/os-release && echo "$VERSION_CODENAME")
        fi
        # If the list file contains the current codename and it's NOT a known-supported one
        # (focal, jammy are the only ones Ookla reliably supports)
        local supported_codenames="focal|jammy"
        if [ -n "$current_codename" ] && ! echo "$current_codename" | grep -qE "^($supported_codenames)$"; then
            if grep -q "$current_codename" "$OOKLA_LIST" 2>/dev/null; then
                msg_info "Применяю исправление для неподдерживаемой версии Ubuntu ($current_codename → jammy)..."
                sudo sed -i "s/$current_codename/jammy/g" "$OOKLA_LIST"
            fi
        fi
    fi
    
    run_with_spinner "Обновление пакетов" sudo apt-get update -y -q
    run_with_spinner "Установка speedtest" sudo apt-get install -y -q speedtest
    
    if command -v speedtest &> /dev/null; then
        msg_success "Ookla Speedtest CLI установлен успешно"
    else
        msg_warning "Не удалось установить Ookla Speedtest CLI, будет использован iperf3"
        if ! command -v iperf3 &> /dev/null; then
            run_with_spinner "Установка iperf3" sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -q iperf3
        fi
        echo "RU" | sudo tee "${BOT_INSTALL_PATH}/config/.speedtest_mode" > /dev/null
    fi
}

ask_env_details() {
    msg_info "Ввод данных .env..."
    msg_question "Токен бота: " T; msg_question "ID администратора: " A; msg_question "Имя пользователя (необязательно): " U; msg_question "Имя бота (необязательно): " N
    local default_cid=""
    if [ -n "$T" ] && [[ "$T" =~ ^([0-9]+): ]]; then
        default_cid="${BASH_REMATCH[1]}"
    fi
    msg_question "Telegram Client ID (@BotFather -> Login Widget) [${default_cid}]: " CID_INPUT
    TG_CLIENT_ID="${CID_INPUT:-$default_cid}"
    msg_question "Telegram Client Secret (необязательно): " TG_CLIENT_SECRET
    msg_question "Внутренний веб-порт [8080]: " P; if [ -z "$P" ]; then WEB_PORT="8080"; else WEB_PORT="$P"; fi
    msg_question "Sentry DSN (необязательно): " SENTRY_DSN

    msg_question "Включить Web-UI? (y/n) [y]: " W
    if [[ "$W" =~ ^[Nn]$ ]]; then
        ENABLE_WEB="false"
        SETUP_HTTPS="false"
        WEB_PUBLIC_URL=""
        WEB_TLS_MODE="disabled"
    else
        ENABLE_WEB="true"
        GEN_PASS=$(tr -dc A-Za-z0-9 </dev/urandom | head -c 12)
        local managed_site="false"
        if [ -n "$WEB_PUBLIC_URL" ] && parse_tls_url "$WEB_PUBLIC_URL"; then
            local previous_site="/etc/nginx/sites-available/${WEB_DOMAIN}"
            if [ -f "/etc/nginx/sites-available/tgbot-panel-${TLS_CERT_NAME}.conf" ] || \
                { [ -n "$WEB_DOMAIN" ] && [ -f "$previous_site" ] && \
                  grep -q "proxy_pass http://127.0.0.1:" "$previous_site" && \
                  grep -q "access_log /var/log/nginx/${WEB_DOMAIN}_access.log" "$previous_site"; }; then
                managed_site="true"
            fi
        else
            WEB_PUBLIC_URL=""
        fi

        if [ "$managed_site" == "true" ]; then
            SETUP_HTTPS="true"
            WEB_TLS_MODE="managed"
        elif [ -n "$WEB_PUBLIC_URL" ]; then
            SETUP_HTTPS="false"
            WEB_TLS_MODE="external"
        else
            local detected_ip="$(detect_public_ipv4)"
            read -p "Публичный домен или IPv4 [${detected_ip:-обязателен}]: " TLS_IDENTIFIER
            TLS_IDENTIFIER="${TLS_IDENTIFIER:-$detected_ip}"
            if [ -z "$TLS_IDENTIFIER" ]; then
                msg_error "Не удалось определить публичный IPv4; задайте домен или IPv4 вручную."
                return 1
            fi
            read -p "Управлять локальным Nginx/Certbot? (y/n) [y]: " H
            H="${H:-y}"
            if [[ "$H" =~ ^[Yy]$ ]]; then
                SETUP_HTTPS="true"
                WEB_TLS_MODE="managed"
                HTTPS_PORT="${HTTPS_PORT:-443}"
                read -p "Внешний HTTPS порт [${HTTPS_PORT}]: " HP
                HTTPS_PORT="${HP:-$HTTPS_PORT}"
                read -p "Email для уведомлений Certbot (необязательно): " HTTPS_EMAIL_INPUT
                HTTPS_EMAIL="${HTTPS_EMAIL_INPUT:-$HTTPS_EMAIL}"
                WEB_PUBLIC_URL=$("${PYTHON_BIN}" "${BOT_INSTALL_PATH}/core/tls_config.py" build-url "$TLS_IDENTIFIER" "$HTTPS_PORT") || return 1
            else
                SETUP_HTTPS="false"
                WEB_TLS_MODE="external"
                local detected_url="$("${PYTHON_BIN}" "${BOT_INSTALL_PATH}/core/tls_config.py" build-url "$TLS_IDENTIFIER" 443)" || return 1
                read -p "Публичный HTTPS URL reverse proxy [${detected_url}]: " WEB_PUBLIC_URL_INPUT
                WEB_PUBLIC_URL="${WEB_PUBLIC_URL_INPUT:-$detected_url}"
            fi
        fi
        parse_tls_url "$WEB_PUBLIC_URL" || {
            msg_error "WEB_PUBLIC_URL должен быть корректным HTTPS origin."
            return 1
        }
    fi
    ensure_data_encryption_key
    export T A U N TG_CLIENT_ID TG_CLIENT_SECRET WEB_PORT ENABLE_WEB SETUP_HTTPS HTTPS_DOMAIN HTTPS_EMAIL HTTPS_PORT WEB_PUBLIC_URL WEB_TLS_MODE GEN_PASS SENTRY_DSN
}

write_env_file() {
    local dm=$1; local im=$2; local cn=$3
    local ver=""
    if [ -f "$README_FILE" ]; then ver=$(grep -oP 'img\.shields\.io/badge/version-v\K[\d\.]+' "$README_FILE"); fi
    if [ -z "$ver" ]; then ver="Unknown"; fi
    local debug_setting="true"
    if [ "$GIT_BRANCH" == "main" ]; then debug_setting="false"; fi

    local compose_profile=""
    if [ "$dm" == "docker" ]; then compose_profile="${im}"; fi
    local web_server_host="127.0.0.1"
    if [ "$dm" == "docker" ]; then web_server_host="0.0.0.0"; fi
    local legacy_node_bridge="false"
    if [ "$dm" != "docker" ] && [ "${LEGACY_NODE_BRIDGE:-false}" == "true" ]; then
        web_server_host="0.0.0.0"
        legacy_node_bridge="true"
    fi
    local web_domain=""
    if [ -n "$HTTPS_DOMAIN" ]; then web_domain="${HTTPS_DOMAIN}"; fi
    local web_tls_mode="${WEB_TLS_MODE:-external}"

    ensure_data_encryption_key

    sudo bash -c "umask 077; cat > ${ENV_FILE}" <<EOF || return 1
TG_BOT_TOKEN="${T}"
TG_ADMIN_ID="${A}"
TG_ADMIN_USERNAME="${U}"
TG_BOT_NAME="${N}"
TG_CLIENT_ID="${TG_CLIENT_ID}"
TG_CLIENT_SECRET="${TG_CLIENT_SECRET}"
DATA_ENCRYPTION_KEY="${DATA_ENCRYPTION_KEY}"
WEB_SERVER_HOST="${web_server_host}"
WEB_SERVER_PORT="${WEB_PORT}"
WEB_PUBLIC_URL="${WEB_PUBLIC_URL}"
WEB_DOMAIN="${web_domain}"
HTTPS_PORT="${HTTPS_PORT}"
HTTPS_EMAIL="${HTTPS_EMAIL}"
WEB_TLS_MODE="${web_tls_mode}"
LEGACY_NODE_BRIDGE="${legacy_node_bridge}"
INSTALL_MODE="${im}"
DEPLOY_MODE="${dm}"
TG_BOT_CONTAINER_NAME="${cn}"
ENABLE_WEB_UI="${ENABLE_WEB}"
TG_WEB_INITIAL_PASSWORD="${GEN_PASS}"
DEBUG="${debug_setting}"
SENTRY_DSN="${SENTRY_DSN}"
INSTALLED_VERSION="${ver}"
COMPOSE_PROFILES="${compose_profile}"
DEFAULT_LANGUAGE="${TARGET_LANG:-ru}"
EOF
    sudo chmod 600 "${ENV_FILE}" || return 1

    # Create installstate file
    local installstate_file="${BOT_INSTALL_PATH}/installstate"
    sudo bash -c "cat > ${installstate_file}" <<EOF
install_mode=${im}
deploy_mode=${dm}
installed_at=$(date -Iseconds)
version=${ver}
branch=${GIT_BRANCH}
EOF
    sudo chmod 644 "${installstate_file}"
}

ensure_env_variables() {
    # Check and add missing environment variables to .env file
    # This ensures compatibility between versions
    
    if [ ! -f "${ENV_FILE}" ]; then
        msg_warning ".env файл не найден, пропуск проверки переменных."
        return 0
    fi
    
    msg_info "Проверка переменных окружения..."
    local changes_made=false
    
    # List of variables with their default values
    # Format: "VAR_NAME|default_value|description"
    local deploy_mode_from_env=$(grep '^DEPLOY_MODE=' "${ENV_FILE}" | cut -d'=' -f2 | tr -d '"')
    local default_web_host="127.0.0.1"
    if [ "$deploy_mode_from_env" == "docker" ]; then default_web_host="0.0.0.0"; fi
    local ENV_VARS=(
        "WEB_SERVER_HOST|${default_web_host}|Хост веб-сервера"
        "WEB_SERVER_PORT|8080|Порт веб-сервера"
        "INSTALL_MODE|secure|Режим установки"
        "DEPLOY_MODE|systemd|Режим деплоя"
        "ENABLE_WEB_UI|true|Включить веб-интерфейс"
        "DEBUG|false|Режим отладки"
        "TG_BOT_NAME|VPS Bot|Имя бота"
        "DEFAULT_LANGUAGE|${TARGET_LANG:-ru}|Язык по умолчанию"
    )

    if ! is_node_context; then
        ENV_VARS=("DATA_ENCRYPTION_KEY||Ключ шифрования данных" "${ENV_VARS[@]}")
    fi

    for var_entry in "${ENV_VARS[@]}"; do
        local var_name=$(echo "$var_entry" | cut -d'|' -f1)
        local default_val=$(echo "$var_entry" | cut -d'|' -f2)
        
        if ! grep -q "^${var_name}=" "${ENV_FILE}"; then
            if [ "$var_name" == "DATA_ENCRYPTION_KEY" ]; then
                if [ -z "$DATA_ENCRYPTION_KEY" ] && [ -f "${LEGACY_SECURITY_KEY_FILE}" ]; then
                    DATA_ENCRYPTION_KEY=$(tr -d '\r\n' < "${LEGACY_SECURITY_KEY_FILE}")
                fi
                ensure_data_encryption_key
                echo -e "${C_YELLOW}  + Добавлена переменная ${var_name}=[REDACTED]${C_RESET}"
                sudo bash -c "echo '${var_name}=\"${DATA_ENCRYPTION_KEY}\"' >> ${ENV_FILE}"
            else
                echo -e "${C_YELLOW}  + Добавлена переменная ${var_name}=${default_val}${C_RESET}"
                sudo bash -c "echo '${var_name}=\"${default_val}\"' >> ${ENV_FILE}"
            fi
            changes_made=true
        fi
    done
    
    if ! grep -q "^TG_CLIENT_ID=" "${ENV_FILE}"; then
        local current_tok=$(grep '^TG_BOT_TOKEN=' "${ENV_FILE}" 2>/dev/null | cut -d'=' -f2- | tr -d '"' | tr -d "'")
        local default_cid=""
        if [ -n "$current_tok" ] && [[ "$current_tok" =~ ^([0-9]+): ]]; then
            default_cid="${BASH_REMATCH[1]}"
        fi
        local cid_val="$default_cid"
        if [ -t 0 ] && [ "$AUTO_MODE" != "true" ]; then
            echo ""
            msg_info "Новый метод авторизации Telegram Login (OIDC)!"
            echo -e "${C_CYAN}В @BotFather выберите бота -> Bot Settings -> Login Widget, укажите Redirect URLs.${C_RESET}"
            read -p "$(echo -e "${C_BOLD}Введите Telegram Client ID [${default_cid}]: ${C_RESET}")" cid_in
            cid_val="${cid_in:-$default_cid}"
        fi
        sudo bash -c "echo 'TG_CLIENT_ID=\"${cid_val}\"' >> ${ENV_FILE}"
        echo -e "${C_YELLOW}  + Добавлена переменная TG_CLIENT_ID=${cid_val}${C_RESET}"
        changes_made=true
    fi

    if ! grep -q "^TG_CLIENT_SECRET=" "${ENV_FILE}"; then
        local csecret_val=""
        if [ -t 0 ] && [ "$AUTO_MODE" != "true" ]; then
            read -p "$(echo -e "${C_BOLD}Введите Telegram Client Secret (необязательно, Enter для пропуска): ${C_RESET}")" csecret_in
            csecret_val="${csecret_in}"
        fi
        sudo bash -c "echo 'TG_CLIENT_SECRET=\"${csecret_val}\"' >> ${ENV_FILE}"
        echo -e "${C_YELLOW}  + Добавлена переменная TG_CLIENT_SECRET=\"${csecret_val}\"${C_RESET}"
        changes_made=true
    fi

    # Add optional variables if not present (with empty defaults)
    local OPTIONAL_VARS=(
        "SENTRY_DSN"
        "TG_ADMIN_USERNAME"
        "TG_BOT_CONTAINER_NAME"
        "COMPOSE_PROFILES"
        "WEB_DOMAIN"
        "WEB_PUBLIC_URL"
        "HTTPS_PORT"
        "HTTPS_EMAIL"
        "WEB_TLS_MODE"
        "LEGACY_NODE_BRIDGE"
        "TG_CLIENT_ID"
        "TG_CLIENT_SECRET"
    )
    
    for var_name in "${OPTIONAL_VARS[@]}"; do
        if ! grep -q "^${var_name}=" "${ENV_FILE}"; then
            sudo bash -c "echo '${var_name}=\"\"' >> ${ENV_FILE}"
            changes_made=true
        fi
    done
    
    if [ "$changes_made" = true ]; then
        msg_success "Переменные окружения обновлены."
    else
        msg_success "Все переменные актуальны."
    fi
}

check_docker_deps() {
    if ! command -v docker >/dev/null; then
        curl -fsSL https://get.docker.com -o "$snapshot/get-docker.sh" || return 1
        run_with_spinner Docker sudo sh "$snapshot/get-docker.sh" || return 1
    fi
    docker info >/dev/null || return 1
    docker compose version >/dev/null 2>&1 || docker-compose version >/dev/null || return 1
}

# Bind mounts hide the ownership set by the Dockerfile (tgbot = 1001:1001).
prepare_docker_data() {
    local owner
    case "$1" in
        secure) owner="1001:1001" ;;
        root) owner="0:0" ;;
        *) return 1 ;;
    esac
    local dir
    for dir in "${BOT_INSTALL_PATH}/config" "${BOT_INSTALL_PATH}/logs" "${BOT_INSTALL_PATH}/migrations"; do
        [ ! -L "$dir" ] || return 1
        sudo mkdir -p "$dir" || return 1
        sudo chown -hR "$owner" "$dir" || return 1
    done
}

create_dockerfile() {
    if [ ! -f "${BOT_INSTALL_PATH}/Dockerfile" ]; then
        msg_error "Dockerfile отсутствует в клонированном репозитории."
        return 1
    fi
}

create_docker_compose_yml() {
        if [ ! -f "${DOCKER_COMPOSE_FILE}" ]; then
                msg_error "docker-compose.yml отсутствует в клонированном репозитории."
                return 1
        fi
}

configure_watchdog_service() {
    local svc=$1; local script=$2; local desc=$3
    sudo systemctl stop "${svc}" >/dev/null 2>&1 || true
    sudo systemctl disable "${svc}" >/dev/null 2>&1 || true
    sudo tee "/etc/systemd/system/${svc}.service" > /dev/null <<EOF || return 1
[Unit]
Description=${desc}
After=network.target

[Service]
Type=oneshot
User=$(if [ "$(read_env_value INSTALL_MODE)" = secure ]; then echo "$SERVICE_USER"; else echo root; fi)
WorkingDirectory=${BOT_INSTALL_PATH}
EnvironmentFile=${BOT_INSTALL_PATH}/.env
ExecStart=${VENV_PATH}/bin/python ${script} --crash-alert
TimeoutStartSec=30
EOF
    sudo systemctl daemon-reload || return 1
}

create_and_start_service() {
    local svc=$1; local script=$2; local mode=$3; local desc=$4
    local user="root"; if [ "$mode" == "secure" ] && [ "$svc" == "$SERVICE_NAME" ]; then user=${SERVICE_USER}; fi

    if [ "$svc" == "$WATCHDOG_SERVICE_NAME" ]; then
        # Watchdog is an event-driven OnFailure crash handler (Type=oneshot).
        # Consumes 0 MB RAM in idle and only triggers if tg-bot crashes unexpectedly.
        configure_watchdog_service "${svc}" "${script}" "${desc}" || return 1
        msg_info "✓ Служба аварийного оповещения ${svc} (${desc}) настроена (OnFailure, 0 МБ RAM в простое)"
        return 0
    fi

    sudo tee "/etc/systemd/system/${svc}.service" > /dev/null <<EOF || return 1
[Unit]
Description=${desc}
After=network.target
OnFailure=tg-watchdog.service

[Service]
Type=simple
User=${user}
WorkingDirectory=${BOT_INSTALL_PATH}
EnvironmentFile=${BOT_INSTALL_PATH}/.env
ExecStart=/usr/bin/python3 .runtime_guard.py agent
Restart=always
SuccessExitStatus=75
RestartSec=5
TimeoutStopSec=20

[Install]
WantedBy=multi-user.target
EOF
    sudo systemctl daemon-reload || return 1
    run_with_spinner "Настройка автозапуска (${desc})" sudo systemctl enable ${svc} || return 1
    msg_info "✓ Автозапуск службы ${svc} (${desc}) настроен"
    run_with_spinner "Запуск службы (${desc})" sudo systemctl restart ${svc}
}

run_db_migrations() {
    local exec_user=$1
    if [ -n "$exec_user" ]; then
        [ -f "$ENV_FILE" ] && [ ! -L "$ENV_FILE" ] || return 1
        sudo chmod 600 "${ENV_FILE}" || return 1
        sudo chown "${SERVICE_USER}:${SERVICE_USER}" "${ENV_FILE}" || return 1
    fi
    printf '\033[90m%s\033[0m\n' "Миграция базы данных и настроек..."
    cd "${BOT_INSTALL_PATH}" || return 1

    # Build env sourcing prefix for all commands
    local env_source=""
    if [ -f "${ENV_FILE}" ]; then
        if [ -n "$exec_user" ]; then
            env_source="set -a; source '${ENV_FILE}' || exit 1; set +a;"
        else
            set -a; source "${ENV_FILE}" || { set +a; return 1; }; set +a
        fi
    fi

    # For secure mode, run as service user with env vars
    local run_cmd=""
    if [ -n "$exec_user" ]; then
        run_cmd="sudo -u ${SERVICE_USER} bash -c"
    fi

    local aerich_bin="${VENV_PATH}/bin/aerich"
    local aerich_cfg="${BOT_INSTALL_PATH}/aerich.ini"

    # Always recreate aerich.ini with correct TOML format (quoted values)
    sudo bash -c "cat > '${aerich_cfg}'" <<'EOF'
[tool.aerich]
tortoise_orm = "core.config.TORTOISE_ORM"
location = "./migrations"
src_folder = "."
EOF

    if [ -n "$exec_user" ]; then sudo chown ${SERVICE_USER} "${aerich_cfg}" 2>/dev/null; fi

    # Helper to run commands with proper env
    _run() {
        if [ -n "$run_cmd" ]; then
            $run_cmd "${env_source} cd ${BOT_INSTALL_PATH} && $*"
        else
            eval "$*"
        fi
    }

    if [ ! -x "$aerich_bin" ]; then
        msg_info "Aerich CLI не найден, пропуск миграций БД."
        return 1
    elif [ ! -d "${BOT_INSTALL_PATH}/migrations/models" ]; then
        run_aerich _run "'$aerich_bin' -c '$aerich_cfg' init-db" || return 1
    else
        run_aerich _run "'$aerich_bin' -c '$aerich_cfg' migrate --name update" || return 1
        run_aerich _run "'$aerich_bin' -c '$aerich_cfg' upgrade" || return 1
    fi

    [ -f "${BOT_INSTALL_PATH}/migrate.py" ] || return 1
    if [ -f "${BOT_INSTALL_PATH}/migrate.py" ]; then
        _run "'${VENV_PATH}/bin/python' '${BOT_INSTALL_PATH}/migrate.py' --lang '${TARGET_LANG}' $MIGRATE_ARGS"
    fi
}

install_systemd_logic() {
    local mode=$1
    agent_install_header "Systemd" "$mode"
    common_install_steps || return 1
    install_extras
    local exec_cmd=""
    if [ "$mode" == "secure" ]; then
        ensure_service_user || return 1
        setup_repo_and_dirs "${SERVICE_USER}" || return 1
        sudo -u ${SERVICE_USER} ${PYTHON_BIN} -m venv "${VENV_PATH}" || return 1
        run_with_spinner "Обновление pip" sudo -u ${SERVICE_USER} "${VENV_PATH}/bin/pip" install --upgrade pip==26.3.1 setuptools==84.1.0 wheel==0.46.3 || return 1
        run_with_spinner "Установка зависимостей" sudo -u ${SERVICE_USER} "${VENV_PATH}/bin/pip" install -r "${BOT_INSTALL_PATH}/requirements.txt" || return 1
        exec_cmd="sudo -u ${SERVICE_USER}"
    else
        setup_repo_and_dirs "root" || return 1
        ${PYTHON_BIN} -m venv "${VENV_PATH}" || return 1
        run_with_spinner "Обновление pip" "${VENV_PATH}/bin/pip" install --upgrade pip==26.3.1 setuptools==84.1.0 wheel==0.46.3 || return 1
        run_with_spinner "Установка зависимостей" "${VENV_PATH}/bin/pip" install -r "${BOT_INSTALL_PATH}/requirements.txt" || return 1
        exec_cmd=""
    fi

    load_cached_env
    ask_env_details || return 1
    write_env_file "systemd" "$mode" "" || return 1
    run_db_migrations "$exec_cmd" || return 1
    create_and_start_service "${WATCHDOG_SERVICE_NAME}" "${BOT_INSTALL_PATH}/watchdog.py" "root" "Наблюдатель" || return 1
    install -m 755 "$BOT_INSTALL_PATH/scripts/runtime_guard.py" "$BOT_INSTALL_PATH/.runtime_guard.py" || return 1
    launch_attempted=yes
    create_and_start_service "${SERVICE_NAME}" "${BOT_INSTALL_PATH}/bot.py" "$mode" "Telegram Bot" || return 1

    msg_info "Создание команды 'tgcp-bot'..."
    sudo bash -c "cat > /usr/local/bin/tgcp-bot" <<EOF || return 1
#!/bin/bash
cd ${BOT_INSTALL_PATH}
${VENV_PATH}/bin/python manage.py "\$@"
EOF
    sudo chmod +x /usr/local/bin/tgcp-bot || return 1

    check_runtime "$SERVICE_NAME" systemd || return 1
    local ip=$(curl -s ipinfo.io/ip)
    if [ "$SETUP_HTTPS" == "true" ] && ! setup_nginx_proxy; then return 1; fi
    agent_git update-ref refs/tgbot/installed HEAD || return 1
    cleanup_for_systemd "установки" || msg_warning "$(deploy_text 'Очистка завершена не полностью' 'Cleanup incomplete')"
    echo ""; msg_success "Установка завершена! Панель: http://${ip}:${WEB_PORT}"
    if [ "${ENABLE_WEB}" == "true" ]; then echo -e "${C_CYAN}🔑 ПАРОЛЬ: ${C_BOLD}${GEN_PASS}${C_RESET}"; fi
}

install_docker_logic() {
    local mode=$1
    agent_install_header "Docker" "$mode"
    common_install_steps || return 1
    install_extras
    setup_repo_and_dirs "root" || return 1
    check_docker_deps || return 1
    check_deploy_space docker || return 1
    load_cached_env
    ask_env_details || return 1
    create_dockerfile || return 1
    create_docker_compose_yml || return 1
    local container_name="tg-bot-${mode}"
    local compose_service="bot-${mode}"
    write_env_file "docker" "$mode" "${container_name}" || return 1
    write_env_value WATCHDOG_UID "$(if [ "$mode" = secure ]; then echo 1001; else echo 0; fi)" || return 1
    prepare_docker_data "$mode" || return 1
    cd ${BOT_INSTALL_PATH}
    local dc_cmd=""; if sudo docker compose version &>/dev/null; then dc_cmd="docker compose"; else dc_cmd="docker-compose"; fi
    compose_project --profile "$mode" build || return 1
    docker_migrate "$compose_service" || return 1
    launch_attempted=yes
    compose_project --profile "$mode" up -d --remove-orphans || return 1
    check_runtime "$container_name" docker || return 1
    check_runtime tg-watchdog docker || return 1

    sudo bash -c "cat > /usr/local/bin/tgcp-bot" <<EOF || return 1
#!/bin/bash
cd ${BOT_INSTALL_PATH}
MODE=\$(grep '^INSTALL_MODE=' .env | cut -d'=' -f2 | tr -d '"')
COMPOSE_SERVICE="bot-\$MODE"
if [ "\$1" = "tls" ] && [ "\$2" = "finalize" ]; then
    sudo /usr/bin/python3 "${BOT_INSTALL_PATH}/scripts/tls_finalize.py"
    exit \$?
fi
if [ "\$1" = "restart" ]; then
    sudo $dc_cmd --profile "\$MODE" restart "\$COMPOSE_SERVICE"
    exit \$?
fi
if [ "\$1" = "status" ]; then
    sudo $dc_cmd --profile "\$MODE" ps
    exit \$?
fi
if [ "\$1" = "webpass" ]; then
    sudo $dc_cmd --profile "\$MODE" exec "\$COMPOSE_SERVICE" python manage.py "\$@"
    result=\$?
    if [ \$result -ne 0 ]; then exit \$result; fi
    sudo /usr/bin/python3 "${BOT_INSTALL_PATH}/scripts/tls_finalize.py" clear-initial-password
    exit \$?
fi
sudo $dc_cmd --profile "\$MODE" exec -T "\$COMPOSE_SERVICE" python manage.py "\$@"
EOF
    sudo chmod +x /usr/local/bin/tgcp-bot || return 1

    if [ "$SETUP_HTTPS" == "true" ] && ! setup_nginx_proxy; then return 1; fi
    agent_git update-ref refs/tgbot/installed HEAD || return 1
    cleanup_for_docker "установки" || msg_warning "$(deploy_text 'Очистка завершена не полностью' 'Cleanup incomplete')"
    msg_success "Установка Docker завершена!"
    if [ "${ENABLE_WEB}" == "true" ]; then echo -e "${C_CYAN}🔑 ПАРОЛЬ: ${C_BOLD}${GEN_PASS}${C_RESET}"; fi
}

install_node_logic() {
    if [ -z "$NODE_OP_UPDATE" ]; then
        if [ -f "${ENV_FILE}" ] && grep -q "MODE=node" "${ENV_FILE}"; then op_header "Переустановка НОДЫ"; else op_header "Установка НОДЫ"; fi
    fi
    local node_backend="${NODE_BACKEND:-$(read_env_value DEPLOY_MODE)}"
    local node_mode="${NODE_MODE:-$(read_env_value INSTALL_MODE)}"
    node_backend=${node_backend:-systemd}
    node_mode=${node_mode:-root}
    case "$node_backend/$node_mode" in systemd/root|systemd/secure|docker/root|docker/secure) ;; *) return 1 ;; esac
    FORCE_NODE_MODE="yes"
    if [ -n "$AUTO_AGENT_URL" ]; then AGENT_URL="$AUTO_AGENT_URL"; fi
    if [ -n "$AUTO_NODE_TOKEN" ]; then NODE_TOKEN="$AUTO_NODE_TOKEN"; fi
    common_install_steps || return 1
    
    if ! setup_repo_and_dirs "root"; then FORCE_NODE_MODE="no"; return 1; fi
    cd "$BOT_INSTALL_PATH" || return 1
    if [ "$node_backend" = systemd ]; then
    if [ ! -d "${VENV_PATH}" ]; then run_with_spinner "Создание venv" ${PYTHON_BIN} -m venv "${VENV_PATH}" || return 1; fi
    run_with_spinner "Обновление pip" "${VENV_PATH}/bin/pip" install --upgrade pip==26.3.1 setuptools==84.1.0 wheel==0.46.3 || return 1
    run_with_spinner "Установка зависимостей" "${VENV_PATH}/bin/pip" install --require-hashes -r "${BOT_INSTALL_PATH}/node/requirements.txt" || return 1

    # Detect node location and install appropriate speedtest tool
    # (must run after setup_repo_and_dirs so config/ directory exists for .speedtest_mode)
    msg_info "Определение геолокации ноды..."
    NODE_COUNTRY=$(get_country_code_by_ip)
    
    if [ "$NODE_COUNTRY" == "RU" ]; then
        msg_info "Нода в России - используем iperf3"
        run_with_spinner "Установка iperf3" sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -q iperf3
    else
        msg_info "Нода не в России - устанавливаем Ookla Speedtest CLI"
        install_ookla_speedtest
        # Also install iperf3 as fallback
        run_with_spinner "Установка iperf3" sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -q iperf3
    fi
    fi
    if [ -n "$NODE_OP_UPDATE" ]; then
        AGENT_URL=$(read_env_value AGENT_BASE_URL)
        NODE_TOKEN=$(read_env_value AGENT_TOKEN)
    else
        load_cached_env
        msg_question "URL агента (http://IP:8080): " AGENT_URL
        msg_question "Токен: " NODE_TOKEN
    fi
    [ -n "$NODE_TOKEN" ] && [ -n "$AGENT_URL" ] || return 1
    if [ -n "$NODE_OP_UPDATE" ] || { [[ "$RESTORE_CHOICE" =~ ^[Yy]$ ]] && grep -q '^MODE=node$' "$ENV_FILE"; }; then
        write_env_value AGENT_BASE_URL "$AGENT_URL" || return 1
        write_env_value AGENT_TOKEN "$NODE_TOKEN" || return 1
        local version
        version=$(grep -oP '^## \[\K[0-9.]+' docs/CHANGELOG.md | head -1)
        if [ -n "$version" ]; then write_env_value INSTALLED_VERSION "$version" || return 1; fi
    else
    local saved_node_name=""
    local saved_node_name_sync_mode=""
    if [ -f "${ENV_BACKUP_FILE}" ]; then
        saved_node_name=$(grep "^NODE_NAME=" "${ENV_BACKUP_FILE}" | cut -d'=' -f2- | tr -d '"')
        saved_node_name_sync_mode=$(grep "^NODE_NAME_SYNC_MODE=" "${ENV_BACKUP_FILE}" | cut -d'=' -f2- | tr -d '"' | xargs)
    fi
    mapfile -t node_name_defaults < <(resolve_node_name_defaults "$saved_node_name" "$saved_node_name_sync_mode" "$AGENT_URL" "$NODE_TOKEN")
    local initial_node_name="${node_name_defaults[0]}"
    local initial_node_name_sync_mode="${node_name_defaults[1]}"
    local ver="Unknown"; if [ -f "$README_FILE" ]; then ver=$(grep -oP 'img\.shields\.io/badge/version-v\K[\d\.]+' "$README_FILE"); fi
    sudo bash -c "umask 077; cat > ${ENV_FILE}" <<EOF || return 1
MODE=node
AGENT_BASE_URL="${AGENT_URL}"
AGENT_TOKEN="${NODE_TOKEN}"
NODE_NAME="${initial_node_name}"
NODE_NAME_SYNC_MODE="${initial_node_name_sync_mode:-agent}"
NODE_UPDATE_INTERVAL=5
INSTALLED_VERSION="${ver}"
DEFAULT_LANGUAGE="${TARGET_LANG:-ru}"
EOF
    
    # Check and restore/configure agent monitoring variables if settings were restored
    if [[ "$RESTORE_CHOICE" =~ ^[Yy]$ ]] && [ -f "${ENV_BACKUP_FILE}" ]; then
        local saved_bot_token=$(grep "^BOT_TOKEN=" "${ENV_BACKUP_FILE}" | cut -d'=' -f2- | tr -d '"' | xargs)
        local saved_chat_ids=$(grep "^CRITICAL_ALERT_CHAT_IDS=" "${ENV_BACKUP_FILE}" | cut -d'=' -f2- | tr -d '"' | xargs)
        local saved_delay=$(grep "^AGENT_ALERT_DELAY_SECONDS=" "${ENV_BACKUP_FILE}" | cut -d'=' -f2- | tr -d '"')
        
        # Ask user if monitoring variables are missing or empty
        local need_bot_token=""
        local need_chat_ids=""
        
        if [ -z "$saved_bot_token" ]; then
            need_bot_token="yes"
        fi
        if [ -z "$saved_chat_ids" ]; then
            need_chat_ids="yes"
        fi
        
        # If any monitoring variable is missing, ask if user wants to configure them
        if [ -n "$need_bot_token" ] || [ -n "$need_chat_ids" ]; then
            echo ""
            echo -e "${C_YELLOW}⚠️  Обнаружены пустые переменные для мониторинга агента:${C_RESET}"
            [ -n "$need_bot_token" ] && echo -e "  • BOT_TOKEN (токен бота)"
            [ -n "$need_chat_ids" ] && echo -e "  • CRITICAL_ALERT_CHAT_IDS (ID чатов для алертов)"
            echo ""
            read -p "$(echo -e "${C_CYAN}❓ Настроить мониторинг агента сейчас? (y/n) [n]: ${C_RESET}")" setup_monitoring
            setup_monitoring=${setup_monitoring:-n}
            
            if [[ "$setup_monitoring" =~ ^[Yy]$ ]]; then
                echo ""
                echo -e "${C_CYAN}Настройка мониторинга агента:${C_RESET}"
                echo -e "${C_YELLOW}Важно:${C_RESET} не используйте chat_id другого бота (Telegram блокирует отправку боту от бота)."
                echo ""
                echo -e "${C_YELLOW}Как получить Chat ID:${C_RESET}"
                echo -e "  • Напишите боту @userinfobot команду /start"
                echo -e "  • Или добавьте бота в группу и используйте /start"
                echo ""
                
                if [ -n "$need_bot_token" ]; then
                    read -p "Введите BOT_TOKEN: " saved_bot_token
                fi
                
                if [ -n "$need_chat_ids" ]; then
                    read -p "Введите CRITICAL_ALERT_CHAT_IDS (через запятую): " saved_chat_ids
                fi
            fi
        fi
        
        # Add monitoring variables to .env if monitoring was configured (has BOT_TOKEN and CHAT_IDS)
        if [ -n "$saved_bot_token" ] && [ -n "$saved_chat_ids" ]; then
            echo "" | sudo tee -a "${ENV_FILE}" > /dev/null
            echo "# Agent Monitoring Configuration" | sudo tee -a "${ENV_FILE}" > /dev/null
            echo "BOT_TOKEN=\"${saved_bot_token}\"" | sudo tee -a "${ENV_FILE}" > /dev/null
            echo "CRITICAL_ALERT_CHAT_IDS=\"${saved_chat_ids}\"" | sudo tee -a "${ENV_FILE}" > /dev/null
            [ -n "$saved_delay" ] && echo "AGENT_ALERT_DELAY_SECONDS=\"${saved_delay}\"" | sudo tee -a "${ENV_FILE}" > /dev/null
            msg_info "✓ Переменные мониторинга добавлены в .env"
        fi
    fi
    
    fi
    sed -i -E '/^(DEPLOY_MODE|INSTALL_MODE|NODE_UID)=/d' "$ENV_FILE" || return 1
    local uid=0
    [ "$node_mode" != secure ] || uid=1001
    printf '\nDEPLOY_MODE="%s"\nINSTALL_MODE="%s"\nNODE_UID="%s"\n' "$node_backend" "$node_mode" "$uid" >> "$ENV_FILE" || return 1
    chmod 600 "$ENV_FILE" || return 1
    [ -f scripts/runtime_guard.py ] || return 1
    prepare_node_client || return 1
    rm -f config/.node-ready || return 1
    if [ "$node_backend" = docker ]; then
        check_docker_deps || return 1
        check_deploy_space docker || return 1
        cp node/compose.yml docker-compose.yml && cp node/.dockerignore .dockerignore || return 1
        chown -hR "$uid:$uid" config logs/node .env client || return 1
        launch_attempted=yes
        compose_project up -d --build --remove-orphans || return 1
    else
        local node_user=root
        if [ "$node_mode" = secure ]; then
            ensure_service_user || return 1
            node_user="$SERVICE_USER"
            chown -hR "$node_user:$node_user" config logs/node .env client || return 1
        fi
        cat > "/etc/systemd/system/${NODE_SERVICE_NAME}.service" <<EOF || return 1
[Unit]
Description=Telegram Bot Node Client
After=network.target
[Service]
Type=simple
User=$node_user
WorkingDirectory=$BOT_INSTALL_PATH
EnvironmentFile=$ENV_FILE
ExecStart=$VENV_PATH/bin/python scripts/runtime_guard.py node
Restart=always
RestartSec=10
[Install]
WantedBy=multi-user.target
EOF
        launch_attempted=yes
        systemctl daemon-reload && systemctl enable --now "$NODE_SERVICE_NAME" || return 1
    fi
    check_runtime "$NODE_SERVICE_NAME" "$node_backend" || return 1
    cleanup_for_node "$node_backend" || msg_warning "$(deploy_text 'Очистка завершена не полностью' 'Cleanup incomplete')"
    msg_success "$(deploy_text 'Нода запущена' 'Node running') ($node_backend/$node_mode)"
}

update_bot() {
    op_header "Обновление $(target_label)"
    if [ -f "${ENV_FILE}" ] && grep -q "MODE=node" "${ENV_FILE}"; then
        snapshot_runtime || return 1
        NODE_OP_UPDATE="yes"; install_node_logic; local rc=$?; NODE_OP_UPDATE=""; return $rc
    fi
    if [ ! -d "${BOT_INSTALL_PATH}/.git" ]; then msg_error "Git не найден."; return 1; fi
    echo "" > /tmp/${SERVICE_NAME}_install.log
    local exec_cmd=""
    if [ "$(stat -c %U "$BOT_INSTALL_PATH/.git")" = "$SERVICE_USER" ]; then exec_cmd="sudo -u ${SERVICE_USER}"; fi

    cd "${BOT_INSTALL_PATH}" || return 1
    # A --depth 1 clone tracks only the original branch by default.
    local target remote_ref="refs/remotes/origin/$GIT_BRANCH"
    if ! git check-ref-format "refs/heads/$GIT_BRANCH" ||
       ! run_with_spinner "Получение обновлений Git (fetch)" $exec_cmd git fetch origin "+refs/heads/$GIT_BRANCH:$remote_ref" ||
       ! target=$(agent_git rev-parse --verify --quiet "${remote_ref}^{commit}"); then
        msg_error "Не удалось получить ветку агента: origin/$GIT_BRANCH"
        return 1
    fi
    # Legacy Docker deployments removed the host sources after building.
    if [ -f "$BOT_INSTALL_PATH/bot.py" ] || ! grep -Eq '^DEPLOY_MODE="?docker"?$' "$ENV_FILE"; then
        local json_report status
        json_report=$(run_integrity_cmd check --json)
        status=$(echo "$json_report" | grep -oP '"status":\s*"\K[^"]+' | head -n 1)
        case "$status" in
            OK|CUSTOM_ACTIVE|MODIFIED) ;;
            *) msg_error "Проверка целостности не выполнена. Обновление отменено."; return 1 ;;
        esac
        if [ "$status" == "MODIFIED" ]; then
            echo ""
            msg_warning "Внимание! Обнаружены локальные изменения системных файлов."
            run_integrity_cmd check
            echo ""
            echo "  1) Создать автоматический бэкап в .backups/ и продолжить (Рекомендуется)"
            echo "  2) Обновить без бэкапа (стереть локальные изменения)"
            echo "  3) Отменить обновление"
            read -p "$(echo -e "${C_BOLD}Ваш выбор [1/2/3]: ${C_RESET}")" mod_choice
            case $mod_choice in
                2)
                    msg_warning "Продолжение обновления без создания бэкапа..."
                    ;;
                3)
                    msg_info "Обновление отменено пользователем."
                    return 0
                    ;;
                1|*)
                    if ! run_integrity_cmd backup; then
                        msg_error "Не удалось создать бэкап; обновление отменено."
                        return 1
                    fi
                    ;;
            esac
        fi
    fi

    # Preserve the last installed revision even if the first upgrade fails after reset.
    if ! agent_git show-ref --verify --quiet refs/tgbot/installed; then
        agent_git update-ref refs/tgbot/installed HEAD "" || return 1
    fi
    snapshot_runtime || return 1
    reset_and_refresh_vendor "$target" $exec_cmd || return 1
    
    local new_ver=""
    
    if echo "$GIT_BRANCH" | grep -q "release/"; then
        new_ver=$(echo "$GIT_BRANCH" | grep -oP 'release/\K[\d\.]+')
    fi
    
    if [ -z "$new_ver" ] && [ -f "${BOT_INSTALL_PATH}/docs/CHANGELOG.md" ]; then
        new_ver=$(grep -oP '^## \[\K[0-9.]+' "${BOT_INSTALL_PATH}/docs/CHANGELOG.md" | head -1)
    fi
    if [ -z "$new_ver" ] && [ -f "${BOT_INSTALL_PATH}/CHANGELOG.md" ]; then
        new_ver=$(grep -oP '^## \[\K[\d\.]+' "${BOT_INSTALL_PATH}/CHANGELOG.md" | head -n 1)
    fi
    
    if [ -z "$new_ver" ] && [ -f "$README_FILE" ]; then
        new_ver=$(grep -oP 'img\.shields\.io/badge/version-v\K[\d\.]+' "$README_FILE")
    fi

    if [ -n "$new_ver" ] && [ -f "${ENV_FILE}" ]; then
         if grep -q "^INSTALLED_VERSION=" "${ENV_FILE}"; then
             sudo sed -i "s/^INSTALLED_VERSION=.*/INSTALLED_VERSION=\"${new_ver}\"/" "${ENV_FILE}"
         else
             sudo bash -c "echo 'INSTALLED_VERSION=\"${new_ver}\"' >> ${ENV_FILE}"
         fi
    fi

    # Check and add missing environment variables
    ensure_env_variables || return 1
    if ! migrate_web_https; then
        msg_error "Миграция на HTTPS завершилась ошибкой; текущий сервис не был переключён."
        return 1
    fi

    if [ -n "$exec_cmd" ]; then
        sudo chown -hR ${SERVICE_USER}:${SERVICE_USER} "${BOT_INSTALL_PATH}/core/static/vendor" || return 1
    fi

    local current_mode=$(grep '^DEPLOY_MODE=' "${ENV_FILE}" | cut -d'=' -f2 | tr -d '"')
    
    if [ "$current_mode" == "docker" ]; then
        if [ -f "docker-compose.yml" ]; then
            local dc_cmd=""; if sudo docker compose version &>/dev/null; then dc_cmd="docker compose"; else dc_cmd="docker-compose"; fi
            local docker_mode
            docker_mode=$(grep '^INSTALL_MODE=' "${ENV_FILE}" | cut -d'=' -f2 | tr -d '"')
            check_deploy_space docker || return 1
            prepare_docker_data "$docker_mode" || return 1
            write_env_value WATCHDOG_UID "$(if [ "$docker_mode" = secure ]; then echo 1001; else echo 0; fi)" || return 1
            compose_project --profile "$docker_mode" build || return 1
            sudo bash -c "cat > /usr/local/bin/tgcp-bot" <<EOF || return 1
#!/bin/bash
cd ${BOT_INSTALL_PATH}
MODE=\$(grep '^INSTALL_MODE=' .env | cut -d'=' -f2 | tr -d '"')
COMPOSE_SERVICE="bot-\$MODE"
if [ "\$1" = "tls" ] && [ "\$2" = "finalize" ]; then
    sudo /usr/bin/python3 "${BOT_INSTALL_PATH}/scripts/tls_finalize.py"
    exit \$?
fi
if [ "\$1" = "restart" ]; then
    sudo $dc_cmd --profile "\$MODE" restart "\$COMPOSE_SERVICE"
    exit \$?
fi
if [ "\$1" = "status" ]; then
    sudo $dc_cmd --profile "\$MODE" ps
    exit \$?
fi
if [ "\$1" = "webpass" ]; then
    sudo $dc_cmd --profile "\$MODE" exec "\$COMPOSE_SERVICE" python manage.py "\$@"
    result=\$?
    if [ \$result -ne 0 ]; then exit \$result; fi
    sudo /usr/bin/python3 "${BOT_INSTALL_PATH}/scripts/tls_finalize.py" clear-initial-password
    exit \$?
fi
sudo $dc_cmd --profile "\$MODE" exec -T "\$COMPOSE_SERVICE" python manage.py "\$@"
EOF
            sudo chmod +x /usr/local/bin/tgcp-bot || return 1
        else msg_error "Нет docker-compose.yml"; return 1; fi
    else
        run_with_spinner "Обновление pip" $exec_cmd "${VENV_PATH}/bin/pip" install -r "${BOT_INSTALL_PATH}/requirements.txt" --upgrade || return 1
        sudo bash -c "cat > /usr/local/bin/tgcp-bot" <<EOF || return 1
#!/bin/bash
cd ${BOT_INSTALL_PATH}
${VENV_PATH}/bin/python manage.py "\$@"
EOF
        sudo chmod +x /usr/local/bin/tgcp-bot || return 1
        configure_watchdog_service "${WATCHDOG_SERVICE_NAME}" "${BOT_INSTALL_PATH}/watchdog.py" "Наблюдатель" || return 1

    fi
	
    MIGRATE_ARGS=""
    if [ -f "${BOT_INSTALL_PATH}/config/system_config.json" ]; then
        echo ""
        echo -e "${C_CYAN}🔍 Проверка конфигурации...${C_RESET}"
        echo "❓ Хотите сбросить мета-данные WebUI (заголовок, фавикон, SEO) до стандартных?"
        read -p "Сбросить? (y/N): " reset_meta_answer
        if [[ "$reset_meta_answer" =~ ^[Yy]$ ]]; then
            MIGRATE_ARGS="--reset-meta"
            echo -e "${C_YELLOW}⚠️  Будет выполнен сброс мета-данных.${C_RESET}"
        fi
    fi

    if [ "$current_mode" == "docker" ]; then
         local compose_service="bot-${docker_mode}"
         docker_migrate "$compose_service" || return 1
         launch_attempted=yes
         compose_project --profile "$docker_mode" up -d --remove-orphans || return 1
         check_runtime "tg-bot-$docker_mode" docker || return 1
         check_runtime tg-watchdog docker || return 1
    else
         run_db_migrations "$exec_cmd" || return 1
         launch_attempted=yes
         local unit="/etc/systemd/system/$SERVICE_NAME.service"
         [ -f "$BOT_INSTALL_PATH/scripts/runtime_guard.py" ] || return 1
         install -m 755 "$BOT_INSTALL_PATH/scripts/runtime_guard.py" "$BOT_INSTALL_PATH/.runtime_guard.py" || return 1
         sed -i -e "s|^ExecStart=.*bin/python .*bot.py$|ExecStart=/usr/bin/python3 .runtime_guard.py agent|" \
             -e 's/^Restart=on-failure$/Restart=always/' "$unit" || return 1
         grep -Fxq 'ExecStart=/usr/bin/python3 .runtime_guard.py agent' "$unit" || return 1
         grep -q '^SuccessExitStatus=75$' "$unit" || printf '\n[Service]\nSuccessExitStatus=75\n' >> "$unit" || return 1
         systemctl daemon-reload && systemctl restart "$SERVICE_NAME" || return 1
         check_runtime "$SERVICE_NAME" systemd || return 1
    fi

    agent_git update-ref refs/tgbot/installed "$target" || return 1
    if [ "$current_mode" = docker ]; then
        cleanup_for_docker "обновления"
    else
        cleanup_for_systemd "обновления"
    fi || msg_warning "$(deploy_text 'Очистка завершена не полностью' 'Cleanup incomplete')"
    msg_success "Агент обновлён."
    local node_update_runner=()
    if [ "$current_mode" != "docker" ] && [ -n "$exec_cmd" ]; then
        node_update_runner=(sudo -u "$SERVICE_USER")
    fi
    if [ -t 0 ] && ! "${node_update_runner[@]}" /usr/local/bin/tgcp-bot update-nodes --branch "$GIT_BRANCH" --lang ru; then
        msg_warning "Не удалось предложить обновление нод. Повторите: tgcp-bot update-nodes --branch $GIT_BRANCH --lang ru"
    fi
}

check_agent_monitoring_status() {
    if [ ! -f "${ENV_FILE}" ]; then
        echo "выкл"
        return
    fi

    local bot_token_value=$(grep '^BOT_TOKEN=' "${ENV_FILE}" | tail -n 1 | cut -d'=' -f2- | tr -d '"' | xargs)
    local chat_ids_value=$(grep '^CRITICAL_ALERT_CHAT_IDS=' "${ENV_FILE}" | tail -n 1 | cut -d'=' -f2- | tr -d '"' | xargs)

    if [ -n "$bot_token_value" ] && [ -n "$chat_ids_value" ]; then
        echo "вкл"
    else
        echo "выкл"
    fi
}

toggle_agent_monitoring() {
    if [ ! -f "${ENV_FILE}" ]; then
        msg_error "Файл .env не найден!"
        return
    fi

    local current_bot_token=$(grep '^BOT_TOKEN=' "${ENV_FILE}" | tail -n 1 | cut -d'=' -f2- | tr -d '"' | xargs)
    local current_chat_ids=$(grep '^CRITICAL_ALERT_CHAT_IDS=' "${ENV_FILE}" | tail -n 1 | cut -d'=' -f2- | tr -d '"' | xargs)
    local current_node_name=$(grep '^NODE_NAME=' "${ENV_FILE}" | tail -n 1 | cut -d'=' -f2- | tr -d '"')
    local current_node_name_sync_mode=$(grep '^NODE_NAME_SYNC_MODE=' "${ENV_FILE}" | tail -n 1 | cut -d'=' -f2- | tr -d '"' | xargs)
    local current_delay=$(grep '^AGENT_ALERT_DELAY_SECONDS=' "${ENV_FILE}" | tail -n 1 | cut -d'=' -f2- | tr -d '"' | xargs)
    local current_agent_url=$(grep '^AGENT_BASE_URL=' "${ENV_FILE}" | tail -n 1 | cut -d'=' -f2- | tr -d '"' | xargs)
    local current_agent_token=$(grep '^AGENT_TOKEN=' "${ENV_FILE}" | tail -n 1 | cut -d'=' -f2- | tr -d '"' | xargs)
    local status=$(check_agent_monitoring_status)

    if [ "$status" == "вкл" ]; then
        msg_warning "Отключение мониторинга агента..."
        sed -i '/^# Agent Monitoring Configuration$/d' "${ENV_FILE}"
        sed -i '/^DEBUG=/d' "${ENV_FILE}"
        sed -i '/^BOT_TOKEN=/d' "${ENV_FILE}"
        sed -i '/^CRITICAL_ALERT_CHAT_IDS=/d' "${ENV_FILE}"
        sed -i '/^AGENT_ALERT_DELAY_SECONDS=/d' "${ENV_FILE}"
        msg_success "Мониторинг агента отключен. Переменные удалены из .env"
        local deploy_mode=$(grep '^DEPLOY_MODE=' "${ENV_FILE}" | cut -d'=' -f2 | tr -d '"')
        if [ "$deploy_mode" == "docker" ]; then
            msg_info "Перезапуск Docker контейнера..."
            local dc_cmd=""; if sudo docker compose version &>/dev/null; then dc_cmd="docker compose"; else dc_cmd="docker-compose"; fi
            compose_project up -d --force-recreate --no-build node || return 1
            check_runtime "$NODE_SERVICE_NAME" docker || return 1
            msg_success "Docker контейнер перезапущен"
        else
            msg_info "Перезапуск ноды..."
            sudo systemctl restart ${NODE_SERVICE_NAME} || return 1
            check_runtime "$NODE_SERVICE_NAME" systemd || return 1
            msg_success "Нода перезапущена"
        fi
    else
        msg_info "Настройка мониторинга агента..."
        if [ -z "$current_bot_token" ]; then
            msg_warning "BOT_TOKEN отсутствует или пустой в .env"
        fi
        if [ -z "$current_chat_ids" ]; then
            msg_warning "CRITICAL_ALERT_CHAT_IDS отсутствует или пустой в .env"
        fi
        if [ -z "$current_node_name" ]; then
            msg_warning "NODE_NAME отсутствует или пустой в .env"
        fi
        if [ -z "$current_delay" ]; then
            msg_warning "AGENT_ALERT_DELAY_SECONDS отсутствует или пустой в .env"
        fi

        echo ""
        echo -e "${C_CYAN}Для работы мониторинга агента нужны:${C_RESET}"
        echo -e "  1. BOT_TOKEN - токен вашего Telegram бота"
        echo -e "  2. CRITICAL_ALERT_CHAT_IDS - ID чатов для критических алертов (через запятую)"
        echo -e "  3. AGENT_ALERT_DELAY_SECONDS - задержка перед отправкой алерта (в секундах)"
        echo -e "  4. NODE_NAME - имя этой ноды (если оставить пустым, будет синхронизироваться с агентом)"
        echo ""
        echo -e "${C_YELLOW}Важно:${C_RESET} не используйте chat_id другого бота (Telegram блокирует отправку боту от бота)."
        echo ""
        echo -e "${C_YELLOW}Как получить Chat ID:${C_RESET}"
        echo -e "  • Напишите боту @userinfobot команду /start"
        echo -e "  • Или добавьте бота в группу и используйте /start"
        echo ""

        local resolved_agent_node_name=""
        if [ -z "$current_node_name" ]; then
            resolved_agent_node_name=$(fetch_node_name_from_agent "$current_agent_url" "$current_agent_token")
            if [ -n "$resolved_agent_node_name" ]; then
                msg_info "Будет использовано имя ноды с агента: ${resolved_agent_node_name}"
            fi
        fi

        read -p "Введите BOT_TOKEN [текущее: ${current_bot_token:-пусто}]: " bot_token
        if [ -z "$bot_token" ]; then
            bot_token="$current_bot_token"
        fi
        if [ -z "$bot_token" ]; then
            msg_error "BOT_TOKEN не может быть пустым!"
            return
        fi

        read -p "Введите CRITICAL_ALERT_CHAT_IDS (через запятую) [текущее: ${current_chat_ids:-пусто}]: " chat_ids
        if [ -z "$chat_ids" ]; then
            chat_ids="$current_chat_ids"
        fi
        if [ -z "$chat_ids" ]; then
            msg_error "CRITICAL_ALERT_CHAT_IDS не может быть пустым!"
            return
        fi

        read -p "Введите NODE_NAME [текущее: ${current_node_name:-${resolved_agent_node_name:-Node}}]: " node_name
        if [ -z "$node_name" ]; then
            node_name="${current_node_name:-${resolved_agent_node_name:-Node}}"
        fi

        local node_name_sync_mode="manual"
        if [ -z "$current_node_name" ] && [ -n "$resolved_agent_node_name" ] && [ "$node_name" = "$resolved_agent_node_name" ]; then
            node_name_sync_mode="agent"
        elif [ -n "$current_node_name_sync_mode" ] && [ "$node_name" = "$current_node_name" ]; then
            node_name_sync_mode="$current_node_name_sync_mode"
        fi

        read -p "Введите AGENT_ALERT_DELAY_SECONDS [текущее: ${current_delay:-15}]: " alert_delay
        if [ -z "$alert_delay" ]; then
            alert_delay="${current_delay:-15}"
        fi

        sed -i '/^# Agent Monitoring Configuration$/d' "${ENV_FILE}"
        sed -i '/^DEBUG=/d' "${ENV_FILE}"
        sed -i '/^BOT_TOKEN=/d' "${ENV_FILE}"
        sed -i '/^CRITICAL_ALERT_CHAT_IDS=/d' "${ENV_FILE}"
        sed -i '/^AGENT_ALERT_DELAY_SECONDS=/d' "${ENV_FILE}"
        sed -i '/^NODE_NAME=/d' "${ENV_FILE}"
        sed -i '/^NODE_NAME_SYNC_MODE=/d' "${ENV_FILE}"
        echo "" >> "${ENV_FILE}"
        echo "DEBUG=\"false\"" >> "${ENV_FILE}"
        echo "BOT_TOKEN=\"${bot_token}\"" >> "${ENV_FILE}"
        echo "CRITICAL_ALERT_CHAT_IDS=\"${chat_ids}\"" >> "${ENV_FILE}"
        echo "AGENT_ALERT_DELAY_SECONDS=\"${alert_delay}\"" >> "${ENV_FILE}"
        echo "NODE_NAME=\"${node_name}\"" >> "${ENV_FILE}"
        echo "NODE_NAME_SYNC_MODE=\"${node_name_sync_mode}\"" >> "${ENV_FILE}"

        msg_success "Мониторинг агента включен/обновлен!"
        local deploy_mode=$(grep '^DEPLOY_MODE=' "${ENV_FILE}" | cut -d'=' -f2 | tr -d '"')
        if [ "$deploy_mode" == "docker" ]; then
            msg_info "Перезапуск Docker контейнера..."
            local dc_cmd=""; if sudo docker compose version &>/dev/null; then dc_cmd="docker compose"; else dc_cmd="docker-compose"; fi
            compose_project up -d --force-recreate --no-build node || return 1
            check_runtime "$NODE_SERVICE_NAME" docker || return 1
            msg_success "Docker контейнер перезапущен"
        else
            msg_info "Перезапуск ноды..."
            sudo systemctl restart ${NODE_SERVICE_NAME} || return 1
            check_runtime "$NODE_SERVICE_NAME" systemd || return 1
            msg_success "Нода перезапущена"
        fi
    fi
}

manage_alert_module() {
    clear
    echo -e "${C_BLUE}${C_BOLD}╔═══════════════════════════════════╗${C_RESET}"
    echo -e "${C_BLUE}${C_BOLD}║       Управление Alert-модулем    ║${C_RESET}"
    echo -e "${C_BLUE}${C_BOLD}╚═══════════════════════════════════╝${C_RESET}"

    local current_token=""
    if [ -f "${ENV_FILE}" ]; then
        current_token=$(grep '^ALERT_BOT_TOKEN=' "${ENV_FILE}" | cut -d'=' -f2- | tr -d '"')
    fi

    if [ -n "$current_token" ]; then
        # Token already set — prompt to remove module
        echo -e "  ${C_GREEN}✅ Alert Bot активен (токен задан)${C_RESET}"
        echo ""
        echo -e "  ${C_YELLOW}Вы хотите удалить (деактивировать) Alert-модуль?${C_RESET}"
        echo "  Это удалит ALERT_BOT_TOKEN из .env и перезапустит сервис."
        echo ""
        read -p "$(echo -e "${C_BOLD}Подтвердить удаление? (y/n): ${C_RESET}")" confirm
        if [[ "$confirm" =~ ^[Yy]$ ]]; then
            # Remove ALERT_BOT_TOKEN line from .env
            sed -i '/^ALERT_BOT_TOKEN=/d' "${ENV_FILE}"
            msg_success "ALERT_BOT_TOKEN удалён из .env"
            # Restart service to apply changes
            if [ "$(read_env_value DEPLOY_MODE)" = docker ]; then
                compose_project up -d --no-build --force-recreate "bot-$(read_env_value INSTALL_MODE)" watchdog || return 1
                check_runtime "tg-bot-$(read_env_value INSTALL_MODE)" docker || return 1
                check_runtime tg-watchdog docker || return 1
            elif systemctl is-active --quiet "${SERVICE_NAME}"; then
                msg_info "Перезапуск сервиса ${SERVICE_NAME}..."
                sudo systemctl restart "${SERVICE_NAME}" || return 1
                msg_success "Сервис перезапущен. Alert-модуль деактивирован."
            else
                msg_warning "Сервис ${SERVICE_NAME} не запущен. Изменения применятся при следующем запуске."
            fi
        else
            msg_info "Отменено."
        fi
    else
        # Token not set — prompt to configure
        echo -e "  ${C_YELLOW}⚠️  Alert Bot не активирован (ALERT_BOT_TOKEN не задан)${C_RESET}"
        echo ""
        echo "  Для активации нужен токен отдельного Telegram-бота."
        echo "  Создайте нового бота через @BotFather и скопируйте токен."
        echo ""
        read -p "$(echo -e "${C_BOLD}Введите токен Alert Bot (или Enter для отмены): ${C_RESET}")" new_token
        if [ -z "$new_token" ]; then
            msg_info "Отменено."
            return
        fi
        # Basic token format check (digits:string)
        if ! echo "$new_token" | grep -qE '^[0-9]+:[A-Za-z0-9_-]{35,}$'; then
            msg_error "Некорректный формат токена. Ожидается: 123456789:ABCdef..."
            return
        fi
        # Save token to .env
        echo "ALERT_BOT_TOKEN=\"${new_token}\"" >> "${ENV_FILE}"
        msg_success "ALERT_BOT_TOKEN сохранён в .env"
        # Restart service
        if [ "$(read_env_value DEPLOY_MODE)" = docker ]; then
            compose_project up -d --no-build --force-recreate "bot-$(read_env_value INSTALL_MODE)" watchdog || return 1
            check_runtime "tg-bot-$(read_env_value INSTALL_MODE)" docker || return 1
            check_runtime tg-watchdog docker || return 1
        elif systemctl is-active --quiet "${SERVICE_NAME}"; then
            msg_info "Перезапуск сервиса ${SERVICE_NAME}..."
            sudo systemctl restart "${SERVICE_NAME}" || return 1
            msg_success "Сервис перезапущен. Alert-модуль активирован!"
        else
            msg_warning "Сервис ${SERVICE_NAME} не запущен. Запустите его вручную."
        fi
    fi
}

manage_custom_modules() {
    if ! ensure_integrity_tools_available; then
        echo ""
        msg_warning "Модуль integrity ещё не установлен в ${BOT_INSTALL_PATH}."
        echo "  Для работы аудита SHA-256 и кастомных модулей необходимо сначала обновить бота."
        echo "  Выберите пункт 1 (Обновить $(target_label)) в главном меню."
        echo ""
        read -p "Нажмите Enter для возврата..."
        return
    fi

    while true; do
        clear
        echo -e "${C_BLUE}${C_BOLD}╔═══════════════════════════════════════════════════════╗${C_RESET}"
        echo -e "${C_BLUE}${C_BOLD}║     Кастомные модули и аудит целостности SHA-256      ║${C_RESET}"
        echo -e "${C_BLUE}${C_BOLD}╚═══════════════════════════════════════════════════════╝${C_RESET}"
        echo "  Директория custom/ изолирована от Git и защищена от перезаписи при обновлениях."
        echo "--------------------------------------------------------"
        echo "  1) Полный аудит целостности SHA-256 (сверка с origin/${GIT_BRANCH})"
        echo "  2) Список активных кастомных модулей и WebUI страниц"
        echo "  3) Создать шаблон кастомного модуля бота (custom/modules/)"
        echo "  4) Создать шаблон кастомной WebUI страницы (маршрут + шаблон)"
        echo "  5) Создать бэкап изменённых системных файлов (.backups/)"
        echo "  6) Показать Git diff с веткой origin/${GIT_BRANCH}"
        echo "  0) Назад в главное меню"
        echo "--------------------------------------------------------"
        read -p "$(echo -e "${C_BOLD}Ваш выбор: ${C_RESET}")" c_choice
        case $c_choice in
            1)
                cd "${BOT_INSTALL_PATH}" || return
                run_integrity_cmd check --upstream -v
                read -p "Нажмите Enter для продолжения..."
                ;;
            2)
                cd "${BOT_INSTALL_PATH}" || return
                run_integrity_cmd list-custom
                read -p "Нажмите Enter для продолжения..."
                ;;
            3)
                cd "${BOT_INSTALL_PATH}" || return
                read -p "$(echo -e "${C_BOLD}Введите имя модуля (латиницей, например my_vpn): ${C_RESET}")" mod_name
                if [ -n "$mod_name" ]; then
                    run_integrity_cmd new-module "$mod_name"
                    if [ -f "${ENV_FILE}" ] && grep -Eq '^INSTALL_MODE="?secure"?$' "${ENV_FILE}"; then
                        sudo chown -R ${SERVICE_USER}:${SERVICE_USER} "${BOT_INSTALL_PATH}/custom" 2>/dev/null || true
                    fi
                    read -p "Перезапустить бота для применения? (y/n): " r_choice
                    if [[ "$r_choice" =~ ^[Yy]$ ]]; then
                        sudo systemctl restart "${SERVICE_NAME}" 2>/dev/null || true
                        msg_success "Сервис перезапущен!"
                    fi
                fi
                read -p "Нажмите Enter..."
                ;;
            4)
                cd "${BOT_INSTALL_PATH}" || return
                read -p "$(echo -e "${C_BOLD}Введите имя страницы (например custom_stats): ${C_RESET}")" page_name
                if [ -n "$page_name" ]; then
                    run_integrity_cmd new-page "$page_name"
                    if [ -f "${ENV_FILE}" ] && grep -Eq '^INSTALL_MODE="?secure"?$' "${ENV_FILE}"; then
                        sudo chown -R ${SERVICE_USER}:${SERVICE_USER} "${BOT_INSTALL_PATH}/custom" 2>/dev/null || true
                    fi
                    read -p "Перезапустить бота для применения? (y/n): " r_choice
                    if [[ "$r_choice" =~ ^[Yy]$ ]]; then
                        sudo systemctl restart "${SERVICE_NAME}" 2>/dev/null || true
                        msg_success "Сервис перезапущен!"
                    fi
                fi
                read -p "Нажмите Enter..."
                ;;
            5)
                cd "${BOT_INSTALL_PATH}" || return
                run_integrity_cmd backup
                read -p "Нажмите Enter для продолжения..."
                ;;
            6)
                cd "${BOT_INSTALL_PATH}" || return
                git fetch origin "$GIT_BRANCH" >/dev/null 2>&1
                git diff "origin/${GIT_BRANCH}" | less -R
                ;;
            0)
                break
                ;;
        esac
    done
}

choose_node_mode() {
    local NODE_BACKEND=systemd NODE_MODE=root selection
    read -r -p "1 Systemd Root | 2 Systemd Secure | 3 Docker Root | 4 Docker Secure [1]: " selection
    case "$selection" in
        1|"") ;;
        2) NODE_MODE=secure ;;
        3) NODE_BACKEND=docker ;;
        4) NODE_BACKEND=docker; NODE_MODE=secure ;;
        *) return 1 ;;
    esac
    deploy_transaction install_node_logic
}

main_menu() {
    local local_version
    while true; do
        local_version=$(get_local_version)
        clear
        echo -e "${C_BLUE}${C_BOLD}╔═══════════════════════════════════╗${C_RESET}"
        echo -e "${C_BLUE}${C_BOLD}║    Менеджер VPS Telegram Бот      ║${C_RESET}"
        echo -e "${C_BLUE}${C_BOLD}╚═══════════════════════════════════╝${C_RESET}"
        check_integrity
        local item_type="агента"
        if [ "$IS_NODE" == "yes" ]; then
            item_type="ноду"
        fi
        echo -e "  Ветка: ${GIT_BRANCH} | Версия: ${local_version}"
        echo -e "  Тип: ${INSTALL_TYPE} | Статус: ${STATUS_MESSAGE}"
        if [ -n "$INTEGRITY_STATUS" ]; then echo -e "  Целостность: ${INTEGRITY_STATUS}"; fi
        echo "--------------------------------------------------------"
        echo "  1) Обновить ${item_type}"
        echo "  2) Удалить ${item_type}"
        echo "  3) Переустановить (Systemd - Secure)"
        echo "  4) Переустановить (Systemd - Root)"
        echo "  5) Переустановить (Docker - Secure)"
        echo "  6) Переустановить (Docker - Root)"
        if [ "$IS_NODE" == "yes" ]; then
            echo -e "${C_GREEN}  7) Установить НОДУ (Клиент)${C_RESET}"
            local monitoring_status=$(check_agent_monitoring_status)
            echo -e "${C_YELLOW}  8) Мониторинг агента (${monitoring_status})${C_RESET}"
        else
            local alert_status="не активен"
            if [ -f "${ENV_FILE}" ] && grep -q '^ALERT_BOT_TOKEN=' "${ENV_FILE}"; then
                alert_status="${C_GREEN}активен${C_RESET}"
            fi
            echo -e "  7) Управление Alert-модулем (${alert_status})"
            echo -e "  8) Кастомные модули и аудит целостности SHA-256"
        fi

        echo "  0) Выход"
        echo "--------------------------------------------------------"
        read -p "$(echo -e "${C_BOLD}Ваш выбор: ${C_RESET}")" choice
        case $choice in
            1) deploy_transaction update_bot; read -p "Нажмите Enter..." ;;
            2) c=""; msg_question "Удалить ${item_type}? (y/n): " c; if [[ "$c" =~ ^[Yy]$ ]]; then uninstall_bot; return; fi ;;
            3) if [ "$IS_NODE" = yes ]; then NODE_BACKEND=systemd NODE_MODE=secure deploy_transaction install_node_logic; else deploy_transaction install_systemd_logic "secure"; fi; read -p "Нажмите Enter..." ;;
            4) if [ "$IS_NODE" = yes ]; then NODE_BACKEND=systemd NODE_MODE=root deploy_transaction install_node_logic; else deploy_transaction install_systemd_logic "root"; fi; read -p "Нажмите Enter..." ;;
            5) if [ "$IS_NODE" = yes ]; then NODE_BACKEND=docker NODE_MODE=secure deploy_transaction install_node_logic; else deploy_transaction install_docker_logic "secure"; fi; read -p "Нажмите Enter..." ;;
            6) if [ "$IS_NODE" = yes ]; then NODE_BACKEND=docker NODE_MODE=root deploy_transaction install_node_logic; else deploy_transaction install_docker_logic "root"; fi; read -p "Нажмите Enter..." ;;
            7)
                if [ "$IS_NODE" == "yes" ]; then
                    choose_node_mode; read -p "Нажмите Enter..."
                else
                    manage_alert_module; read -p "Нажмите Enter..."
                fi
                ;;
            8)
                if [ "$IS_NODE" == "yes" ]; then
                    toggle_agent_monitoring; read -p "Нажмите Enter..."
                else
                    manage_custom_modules
                fi
                ;;
            0) break ;;
        esac
    done
}

if [ "$(id -u)" -ne 0 ]; then msg_error "Нужен root."; exit 1; fi
if [ "$AUTO_MODE" = true ] && [ -n "$AUTO_AGENT_URL" ] && [ -n "$AUTO_NODE_TOKEN" ]; then deploy_transaction install_node_logic; exit $?; fi

check_integrity
if [ "$INSTALL_TYPE" == "НЕТ" ]; then
    clear
    echo -e "${C_BLUE}${C_BOLD}╔═══════════════════════════════════╗${C_RESET}"
    echo -e "${C_BLUE}${C_BOLD}║      Установка VPS Manager Bot    ║${C_RESET}"
    echo -e "${C_BLUE}${C_BOLD}╚═══════════════════════════════════╝${C_RESET}"
    echo -e "  Выберите режим установки:"
    echo "--------------------------------------------------------"
    echo "  1) АГЕНТ (Systemd - Secure)  [Рекомендуется]"
    echo "  2) АГЕНТ (Systemd - Root)    [Полный доступ]"
    echo "  3) АГЕНТ (Docker - Secure)   [Изоляция]"
    echo "  4) АГЕНТ (Docker - Root)     [Docker + Host]"
    echo -e "${C_GREEN}  5) НОДА (Клиент)${C_RESET}"
    echo "  0) Выход"
    echo "--------------------------------------------------------"
    read -p "$(echo -e "${C_BOLD}Ваш выбор: ${C_RESET}")" ch
    case $ch in
        1) deploy_transaction install_systemd_logic "secure"; read -p "Нажмите Enter..." ;;
        2) deploy_transaction install_systemd_logic "root"; read -p "Нажмите Enter..." ;;
        3) deploy_transaction install_docker_logic "secure"; read -p "Нажмите Enter..." ;;
        4) deploy_transaction install_docker_logic "root"; read -p "Нажмите Enter..." ;;
        5|7) choose_node_mode; read -p "Нажмите Enter..." ;;
        0) exit 0 ;;
        *) msg_error "Неверный выбор."; sleep 2 ;;
    esac
    main_menu
else
    main_menu
fi
