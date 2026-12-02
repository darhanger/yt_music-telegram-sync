from __future__ import annotations

from collections.abc import Callable
from typing import Literal

from .localization_uk import UK_TRANSLATIONS

Language = Literal["en", "uk", "ru"]
LanguageSetting = str | Callable[[], str]

DEFAULT_LANGUAGE: Language = "en"
SUPPORTED_LANGUAGES: tuple[Language, ...] = ("en", "uk", "ru")
LANGUAGE_LABELS: dict[Language, str] = {
    "en": "English",
    "uk": "Українська",
    "ru": "Русский",
}

_TRANSLATIONS: dict[Language, dict[str, str]] = {
    "uk": UK_TRANSLATIONS,
    "ru": {
        "window.title": "YT Music → Telegram · v{version}",
        "header.subtitle": "Текущий трек в Telegram",
        "language.label": "Язык",
        "theme.label": "Тема",
        "theme.dark": "Тёмная",
        "theme.light": "Светлая",
        "theme.system": "Системная",
        "setup.navigation": "Настройки",
        "setup.sources_group": "Источники музыки",
        "setup.credentials_group": "Реквизиты Telegram",
        "setup.login_group": "Авторизация",
        "setup.publication_group": "Публикация музыки",
        "setup.emoji_group": "Emoji status",
        "setup.sources_intro": "Настройте сервисы получения текущего трека.",
        "setup.telegram_intro": "Подключите аккаунт Telegram для публикации музыки.",
        "setup.sync_intro": "Выберите, где появится музыка и когда приложение её удалит.",
        "setup.waiting_to_close": "Закрытие после завершения текущей операции…",
        "setup.operation_error": "Ошибка проверки подключения. {error}",
        "telegram.checking_session": "Проверка сессии Telegram…",
        "dialog.ok": "ОК",
        "dialog.yes": "Продолжить",
        "dialog.no": "Отмена",
        "tabs.sources": "Источники",
        "tabs.sync": "  Синхронизация  ",
        "lastfm.username": "Имя пользователя Last.fm",
        "librefm.username": "Имя пользователя Libre.fm",
        "listenbrainz.username": "Имя пользователя ListenBrainz",
        "lastfm.note": (
            "Подключите Libre.fm, ListenBrainz или оба сервиса в Web Scrobbler "
            "и укажите имена пользователя. После HTTP 403 от Last.fm приложение "
            "возьмёт новый трек из сервиса, который первым его покажет. Оставьте "
            "оба поля Last.fm пустыми, чтобы сразу опрашивать альтернативные сервисы."
        ),
        "credentials.show": "Показывать реквизиты",
        "lastfm.get_api_key": "Получить API key",
        "lastfm.test": "Проверить подключение",
        "telegram.phone": "Телефон",
        "telegram.send_code": "1. Отправить код",
        "telegram.code": "Код из Telegram",
        "telegram.password": "Пароль Telegram 2FA",
        "telegram.sign_in": "2. Войти в Telegram",
        "telegram.password_note": (
            "Пароль 2FA используется только при входе и не сохраняется."
        ),
        "behavior.title": "Поведение",
        "behavior.poll": "Интервал опроса, секунд",
        "behavior.absent": "Проверок перед idle",
        "behavior.cache": "Треков в истории",
        "behavior.audio_mode": "Режим аудио",
        "behavior.output_mode": "Куда отправлять музыку",
        "behavior.output_profile": "Профиль",
        "behavior.output_channel": "Личный канал",
        "behavior.output_both": "Профиль + канал",
        "behavior.channel": "Канал для nowplaying",
        "behavior.emoji": "Emoji status при nowplaying",
        "behavior.select": "Выбрать…",
        "behavior.workers": "Параллельных загрузок (1–4)",
        "behavior.remove_idle": "Удалять музыку профиля, когда nowplaying исчез",
        "notifications.title": "Уведомления",
        "notifications.enabled": "Показывать системные уведомления",
        "notifications.sound": "Воспроизводить звук уведомлений",
        "notifications.note": (
            "Отключение звука действует только на уведомления этого приложения."
        ),
        "footer.hint": "Ctrl+S — сохранить",
        "footer.save": "Сохранить",
        "footer.cancel": "Отмена",
        "status.initial": "Заполните параметры и проверьте подключения",
        "status.language_changed": "Язык интерфейса изменён",
        "config.missing": "Не заполнено: {fields}",
        "config.poll_min": "Интервал опроса не может быть меньше 3 секунд",
        "config.absent_range": "Подтверждений отсутствия должно быть от 1 до 20",
        "config.cache_range": "Размер кэша должен быть от 1 до 100",
        "config.audio_mode": "Неизвестный режим аудио",
        "config.workers_range": "Количество загрузчиков должно быть от 1 до 4",
        "config.output_mode": "Неизвестный режим публикации Telegram",
        "config.channel_id": "ID личного канала Telegram должен быть 64-битным числом",
        "config.channel_required": "Выберите личный канал для режима публикации в канал",
        "config.emoji_id": "Telegram emoji status ID должен быть 64-битным числом",
        "config.emoji_required": (
            "Выберите emoji status или отключите его переключателем"
        ),
        "config.language": "Неизвестный язык интерфейса",
        "config.theme": "Неизвестная тема интерфейса",
        "config.not_created": "Конфигурация ещё не создана",
        "config.read_failed": "Не удалось прочитать конфигурацию: {error}",
        "config.invalid": "Некорректная конфигурация: {error}",
        "setup.numeric_invalid": "Числовые параметры заполнены некорректно",
        "setup.api_id_number": "Telegram API ID должен быть числом",
        "setup.api_credentials_required": "Заполните Telegram API ID и API hash",
        "setup.phone_required": "Заполните номер телефона Telegram",
        "lastfm.credentials_required": (
            "Введите имя пользователя и API-ключ Last.fm или оставьте оба поля Last.fm "
            "пустыми и введите имя пользователя Libre.fm или ListenBrainz."
        ),
        "lastfm.checking": "Проверка подключения…",
        "lastfm.error": "Ошибка {provider}. {error}",
        "lastfm.fallback": "Last.fm вернул HTTP 403. Переключение на Libre.fm.",
        "lastfm.fallback_sources": "Last.fm вернул HTTP 403. Переключение на {sources}.",
        "lastfm.fallback_missing": (
            "Сервер вернул HTTP 403. Укажите имя пользователя Libre.fm или ListenBrainz в настройках, "
            "чтобы включить резервный источник."
        ),
        "scrobbling.new_track": "{provider} первым сообщил о треке {track}",
        "lastfm.connected_idle": (
            "Профиль {username} подключён к {provider}. Сейчас ничего не играет."
        ),
        "lastfm.connected_track": (
            "Профиль {username} подключён к {provider}. Сейчас играет {track}"
        ),
        "lastfm.no_user": "Ответ не содержит данных пользователя",
        "lastfm.empty_user": "Сервер вернул пустое имя пользователя",
        "lastfm.http_error": "Сервер вернул HTTP {status}",
        "lastfm.network_error": "Сетевая ошибка ({error_type})",
        "lastfm.invalid_json": "Сервер вернул некорректный JSON",
        "lastfm.unexpected_response": "Сервер вернул неожиданный формат ответа",
        "lastfm.unknown_error": "Неизвестная ошибка API",
        "lastfm.track_metadata_missing": (
            "У текущего трека отсутствуют название или исполнитель"
        ),
        "telegram.session_authorized": "Существующая Telegram-сессия авторизована",
        "telegram.sending_code": "Отправка кода Telegram…",
        "telegram.error": "Ошибка Telegram: {error}",
        "telegram.already_authorized": (
            "Telegram уже авторизован. Нажмите «Сохранить» после изменений"
        ),
        "telegram.code_sent": (
            "Код отправлен. Введите его и нажмите «Войти в Telegram»"
        ),
        "telegram.code_required": "Введите код из Telegram",
        "telegram.authorizing": "Авторизация Telegram…",
        "telegram.2fa_cancelled": (
            "Вход с 2FA отменён. Запросите новый код и повторите вход"
        ),
        "telegram.2fa_retry": (
            "Для продолжения запросите новый код Telegram. При следующем входе "
            "введите пароль 2FA или укажите его во всплывающем окне."
        ),
        "telegram.authorized": (
            "Telegram успешно авторизован. Проверьте параметры и нажмите «Сохранить»"
        ),
        "telegram.client_closed": "Telegram-клиент уже закрыт",
        "telegram.unauthorized": (
            "Telegram не авторизован. Запустите мастер настройки."
        ),
        "telegram.no_user": "Telegram не вернул данные текущего пользователя",
        "telegram.emoji_set_rejected": "Telegram отклонил установку emoji status",
        "telegram.emoji_previous_missing": (
            "Исходный Telegram emoji status не сохранён"
        ),
        "telegram.emoji_restore_rejected": (
            "Telegram отклонил восстановление emoji status"
        ),
        "telegram.channel_set_rejected": "Telegram отклонил смену личного канала",
        "telegram.channel_previous_missing": "Исходный личный канал не сохранён",
        "telegram.channel_restore_rejected": (
            "Telegram отклонил восстановление личного канала"
        ),
        "telegram.channel_unavailable": (
            "Выбранный публичный канал недоступен для показа в профиле"
        ),
        "telegram.telethon_channel_too_old": (
            "Установленная версия Telethon не поддерживает личные каналы Telegram"
        ),
        "telegram.no_document": (
            "Telegram не вернул документ после загрузки трека"
        ),
        "telegram.telethon_too_old": (
            "Установленная версия Telethon не поддерживает Telegram Music on Profile"
        ),
        "telegram.music_add_rejected": "Telegram отклонил добавление музыки профиля",
        "telegram.music_remove_rejected": "Telegram отклонил удаление музыки профиля",
        "telegram.emoji_unsupported": (
            "Неподдерживаемый тип Telegram emoji status: {status_type}"
        ),
        "telegram.2fa_prompt": (
            "Введите пароль двухэтапной аутентификации Telegram.\n"
            "Он используется только сейчас и не сохраняется."
        ),
        "emoji.selecting": "Выбор Telegram emoji status…",
        "emoji.error": "Ошибка Telegram emoji status: {error}",
        "emoji.cancelled": "Выбор Telegram emoji status отменён",
        "emoji.selected": (
            "Emoji status выбран; исходный статус Telegram восстановлен"
        ),
        "emoji.dialog_title": "Emoji status для музыки",
        "emoji.dialog": (
            "Откройте Telegram и установите обычный emoji status, который должен "
            "показываться во время прослушивания.\n\n"
            "После установки вернитесь сюда и нажмите «Продолжить». Приложение считает ID "
            "и сразу восстановит ваш исходный статус.\n\n"
            "Коллекционные статусы не поддерживаются."
        ),
        "setup.saving": "Сохранение настроек…",
        "setup.title": "Настройка",
        "setup.save_error": "Ошибка сохранения: {error}",
        "emoji.telegram_unauthorized": (
            "Telegram не авторизован. Сначала выполните вход в мастере настройки."
        ),
        "emoji.no_user": "Telegram не вернул данные текущего пользователя",
        "emoji.premium_required": "Для emoji status требуется Telegram Premium",
        "emoji.collectible": (
            "Выбран коллекционный статус. Выберите обычный Telegram emoji status."
        ),
        "emoji.not_selected": "Emoji status не выбран",
        "emoji.restore_rejected": (
            "Telegram отклонил восстановление исходного emoji status"
        ),
        "channel.selecting": "Выбор личного канала Telegram…",
        "channel.error": "Ошибка личного канала Telegram: {error}",
        "channel.cancelled": "Выбор личного канала отменён",
        "channel.selected": (
            "Канал «{title}» выбран; исходный личный канал восстановлен"
        ),
        "channel.dialog_title": "Личный канал для музыки",
        "channel.dialog": (
            "Откройте Telegram → Изменить профиль → Личный канал и выберите "
            "публичный канал, в который приложение будет публиковать текущий трек.\n\n"
            "После выбора вернитесь сюда и нажмите «Продолжить». Приложение считает ID "
            "и сразу восстановит исходный личный канал.\n\n"
            "Группы и супергруппы Telegram не поддерживаются."
        ),
        "channel.telegram_unauthorized": (
            "Telegram не авторизован. Сначала выполните вход в мастере настройки."
        ),
        "channel.no_user": "Telegram не вернул данные текущего пользователя",
        "channel.original_unavailable": (
            "Исходный личный канал недоступен; выбор остановлен без изменений"
        ),
        "channel.not_selected": "Личный канал не выбран",
        "channel.unavailable": (
            "Выбранный канал должен быть публичным broadcast-каналом, которым вы управляете"
        ),
        "channel.restore_rejected": (
            "Telegram отклонил восстановление исходного личного канала"
        ),
        "service.stopped": "Остановлено",
        "service.resumed": "Синхронизация возобновлена",
        "service.paused": "Синхронизация приостановлена",
        "service.connecting": "Подключение к источнику треков и Telegram…",
        "service.waiting_for_track": "Проверка текущего трека…",
        "service.idle": "Сейчас ничего не играет",
        "service.idle_cleaned": (
            "Сейчас ничего не играет. Публикации приложения очищены"
        ),
        "service.profile_cleared": "Публикации приложения очищены",
        "service.clear_error": "Очистка: {error}",
        "sync.cleanup_failed": (
            "Не удалось удалить публикаций: {count}. "
            "Они сохранены для повторной очистки."
        ),
        "tray.sync_now": "Синхронизировать сейчас",
        "tray.clear": "Очистить публикации приложения",
        "tray.settings": "Настройки…",
        "tray.language_error": "Не удалось сохранить язык интерфейса. {error}",
        "tray.open_log": "Открыть журнал",
        "tray.open_data": "Открыть папку данных",
        "tray.restart": "Перезапустить",
        "tray.exit": "Выход",
        "tray.resume": "Возобновить",
        "tray.pause": "Приостановить",
        "tray.active": "Синхронизация активна",
        "tray.inactive": "Синхронизация остановлена",
        "tray.synced": "Синхронизировано",
        "tray.sync_error": "Ошибка синхронизации",
        "tray.cleanup_done": "Очистка завершена",
        "tray.setup_open": "Окно настроек уже открыто.",
        "tray.setup_title": "Настройки",
        "tray.setup_open_error": "Ошибка открытия настроек",
        "tray.setup_restart": (
            "После сохранения приложение перезапустится автоматически."
        ),
        "tray.restart_wait": "Сначала сохраните или закройте окно настроек.",
        "tray.restart_wait_title": "Перезапуск отложен",
        "tray.stop_timeout": (
            "Фоновые операции ещё завершаются. Повторите действие через несколько секунд."
        ),
        "tray.stop_timeout_title": "Завершение ещё выполняется",
        "tray.setup_discarded": (
            "Изменения не сохранены; работа продолжена с прежними настройками."
        ),
        "tray.setup_closed": "Настройки закрыты",
        "tray.restart_error": "Ошибка перезапуска",
        "app.already_running": "Приложение уже запущено",
    },
    "en": {
        "window.title": "YT Music → Telegram · v{version}",
        "header.subtitle": "Now playing in Telegram",
        "language.label": "Language",
        "theme.label": "Theme",
        "theme.dark": "Dark",
        "theme.light": "Light",
        "theme.system": "System",
        "setup.navigation": "Settings",
        "setup.sources_group": "Music sources",
        "setup.credentials_group": "Telegram credentials",
        "setup.login_group": "Sign in",
        "setup.publication_group": "Music publishing",
        "setup.emoji_group": "Emoji status",
        "setup.sources_intro": "Connect the services that report your current track.",
        "setup.telegram_intro": "Connect your Telegram account to publish music.",
        "setup.sync_intro": "Choose where your music appears and when the app removes it.",
        "setup.waiting_to_close": "Closing when the current operation finishes…",
        "setup.operation_error": "Connection check failed. {error}",
        "telegram.checking_session": "Checking the Telegram session…",
        "dialog.ok": "OK",
        "dialog.yes": "Continue",
        "dialog.no": "Cancel",
        "tabs.sources": "Sources",
        "tabs.sync": "  Synchronization  ",
        "lastfm.username": "Last.fm username",
        "librefm.username": "Libre.fm username",
        "listenbrainz.username": "ListenBrainz username",
        "lastfm.note": (
            "Connect Libre.fm, ListenBrainz, or both in Web Scrobbler and enter your usernames. "
            "If Last.fm returns HTTP 403, the app uses the first service to report a new track. "
            "Leave both Last.fm fields blank to start polling the alternatives immediately."
        ),
        "credentials.show": "Show credentials",
        "lastfm.get_api_key": "Get API key",
        "lastfm.test": "Test connection",
        "telegram.phone": "Phone",
        "telegram.send_code": "1. Send code",
        "telegram.code": "Telegram code",
        "telegram.password": "Telegram 2FA password",
        "telegram.sign_in": "2. Sign in to Telegram",
        "telegram.password_note": (
            "The 2FA password is used only for sign-in and is not saved."
        ),
        "behavior.title": "Behavior",
        "behavior.poll": "Polling interval, seconds",
        "behavior.absent": "Checks before idle",
        "behavior.cache": "Tracks in history",
        "behavior.audio_mode": "Audio mode",
        "behavior.output_mode": "Music destination",
        "behavior.output_profile": "Profile",
        "behavior.output_channel": "Personal channel",
        "behavior.output_both": "Profile + channel",
        "behavior.channel": "Now playing channel",
        "behavior.emoji": "Emoji status while playing",
        "behavior.select": "Select…",
        "behavior.workers": "Parallel downloads (1–4)",
        "behavior.remove_idle": "Remove profile music when now playing disappears",
        "notifications.title": "Notifications",
        "notifications.enabled": "Show system notifications",
        "notifications.sound": "Play notification sounds",
        "notifications.note": (
            "Disabling sound affects notifications from this application only."
        ),
        "footer.hint": "Ctrl+S — save",
        "footer.save": "Save",
        "footer.cancel": "Cancel",
        "status.initial": "Enter the settings and test the connections",
        "status.language_changed": "Interface language changed",
        "config.missing": "Missing: {fields}",
        "config.poll_min": "The polling interval cannot be shorter than 3 seconds",
        "config.absent_range": "Idle confirmations must be between 1 and 20",
        "config.cache_range": "Cache size must be between 1 and 100",
        "config.audio_mode": "Unknown audio mode",
        "config.workers_range": "The number of download workers must be between 1 and 4",
        "config.output_mode": "Unknown Telegram publishing mode",
        "config.channel_id": "The Telegram personal channel ID must be a 64-bit number",
        "config.channel_required": "Select a personal channel for channel publishing mode",
        "config.emoji_id": "Telegram emoji status ID must be a 64-bit number",
        "config.emoji_required": (
            "Select an emoji status or disable it with the checkbox"
        ),
        "config.language": "Unknown interface language",
        "config.theme": "Unknown interface theme",
        "config.not_created": "The configuration has not been created yet",
        "config.read_failed": "Could not read the configuration: {error}",
        "config.invalid": "Invalid configuration: {error}",
        "setup.numeric_invalid": "One or more numeric settings are invalid",
        "setup.api_id_number": "Telegram API ID must be a number",
        "setup.api_credentials_required": "Enter the Telegram API ID and API hash",
        "setup.phone_required": "Enter the Telegram phone number",
        "lastfm.credentials_required": (
            "Enter a Last.fm username and API key, or leave both Last.fm fields blank "
            "and enter your Libre.fm or ListenBrainz username."
        ),
        "lastfm.checking": "Testing the connection…",
        "lastfm.error": "{provider} error. {error}",
        "lastfm.fallback": "Last.fm returned HTTP 403. Switching to Libre.fm.",
        "lastfm.fallback_sources": "Last.fm returned HTTP 403. Switching to {sources}.",
        "lastfm.fallback_missing": (
            "The server returned HTTP 403. Enter your Libre.fm or ListenBrainz username in Settings "
            "to enable the fallback."
        ),
        "scrobbling.new_track": "{provider} reported {track} first",
        "lastfm.connected_idle": (
            "Connected to {provider} as {username}. Nothing is playing now."
        ),
        "lastfm.connected_track": (
            "Connected to {provider} as {username}. Now playing {track}"
        ),
        "lastfm.no_user": "The response did not include user details",
        "lastfm.empty_user": "The server returned an empty username",
        "lastfm.http_error": "The server returned HTTP {status}",
        "lastfm.network_error": "Network error ({error_type})",
        "lastfm.invalid_json": "The server returned invalid JSON",
        "lastfm.unexpected_response": "The server returned an unexpected response format",
        "lastfm.unknown_error": "Unknown API error",
        "lastfm.track_metadata_missing": (
            "The current track has no title or artist"
        ),
        "telegram.session_authorized": "The existing Telegram session is authorized",
        "telegram.sending_code": "Sending the Telegram code…",
        "telegram.error": "Telegram error: {error}",
        "telegram.already_authorized": (
            "Telegram is already authorized. Click “Save” after making changes"
        ),
        "telegram.code_sent": (
            "Code sent. Enter it and click “Sign in to Telegram”"
        ),
        "telegram.code_required": "Enter the code from Telegram",
        "telegram.authorizing": "Authorizing Telegram…",
        "telegram.2fa_cancelled": (
            "2FA sign-in was cancelled. Request a new code and try again"
        ),
        "telegram.2fa_retry": (
            "Request a new Telegram code to continue. On the next attempt, enter "
            "the 2FA password in the form or in the pop-up dialog."
        ),
        "telegram.authorized": (
            "Telegram authorization succeeded. Review the settings and click “Save”"
        ),
        "telegram.client_closed": "The Telegram client is already closed",
        "telegram.unauthorized": (
            "Telegram is not authorized. Run the setup wizard."
        ),
        "telegram.no_user": "Telegram did not return the current user",
        "telegram.emoji_set_rejected": "Telegram rejected the emoji status update",
        "telegram.emoji_previous_missing": (
            "The original Telegram emoji status was not saved"
        ),
        "telegram.emoji_restore_rejected": (
            "Telegram rejected restoration of the emoji status"
        ),
        "telegram.channel_set_rejected": "Telegram rejected the personal channel update",
        "telegram.channel_previous_missing": "The original personal channel was not saved",
        "telegram.channel_restore_rejected": (
            "Telegram rejected restoration of the personal channel"
        ),
        "telegram.channel_unavailable": (
            "The selected public channel is not available for profile display"
        ),
        "telegram.telethon_channel_too_old": (
            "The installed Telethon version does not support Telegram personal channels"
        ),
        "telegram.no_document": (
            "Telegram did not return a document after uploading the track"
        ),
        "telegram.telethon_too_old": (
            "The installed Telethon version does not support Telegram Music on Profile"
        ),
        "telegram.music_add_rejected": "Telegram rejected adding profile music",
        "telegram.music_remove_rejected": "Telegram rejected removing profile music",
        "telegram.emoji_unsupported": (
            "Unsupported Telegram emoji status type: {status_type}"
        ),
        "telegram.2fa_prompt": (
            "Enter your Telegram two-step verification password.\n"
            "It is used only now and is not saved."
        ),
        "emoji.selecting": "Selecting a Telegram emoji status…",
        "emoji.error": "Telegram emoji status error: {error}",
        "emoji.cancelled": "Telegram emoji status selection cancelled",
        "emoji.selected": (
            "Emoji status selected; the original Telegram status was restored"
        ),
        "emoji.dialog_title": "Emoji status for music",
        "emoji.dialog": (
            "Open Telegram and set the regular emoji status that should appear "
            "while you are listening.\n\n"
            "Return here after setting it and click Continue. The application will read "
            "its ID and immediately restore your original status.\n\n"
            "Collectible statuses are not supported."
        ),
        "setup.saving": "Saving settings…",
        "setup.title": "Setup",
        "setup.save_error": "Save error: {error}",
        "emoji.telegram_unauthorized": (
            "Telegram is not authorized. Sign in through the setup window first."
        ),
        "emoji.no_user": "Telegram did not return the current user",
        "emoji.premium_required": "Telegram Premium is required for emoji status",
        "emoji.collectible": (
            "A collectible status was selected. Select a regular Telegram emoji status."
        ),
        "emoji.not_selected": "No emoji status was selected",
        "emoji.restore_rejected": (
            "Telegram rejected restoration of the original emoji status"
        ),
        "channel.selecting": "Selecting a Telegram personal channel…",
        "channel.error": "Telegram personal channel error: {error}",
        "channel.cancelled": "Personal channel selection cancelled",
        "channel.selected": (
            "Channel “{title}” selected; the original personal channel was restored"
        ),
        "channel.dialog_title": "Personal channel for music",
        "channel.dialog": (
            "Open Telegram → Edit Profile → Personal Channel and select the public "
            "channel where the application should publish the current track.\n\n"
            "Return here after selecting it and click Continue. The application will read "
            "its ID and immediately restore your original personal channel.\n\n"
            "Telegram groups and supergroups are not supported."
        ),
        "channel.telegram_unauthorized": (
            "Telegram is not authorized. Sign in through the setup window first."
        ),
        "channel.no_user": "Telegram did not return the current user",
        "channel.original_unavailable": (
            "The original personal channel is unavailable; selection stopped without changes"
        ),
        "channel.not_selected": "No personal channel was selected",
        "channel.unavailable": (
            "The selected channel must be a public broadcast channel you administer"
        ),
        "channel.restore_rejected": (
            "Telegram rejected restoration of the original personal channel"
        ),
        "service.stopped": "Stopped",
        "service.resumed": "Synchronization resumed",
        "service.paused": "Synchronization paused",
        "service.connecting": "Connecting to the track source and Telegram…",
        "service.waiting_for_track": "Checking now playing…",
        "service.idle": "Nothing is playing now",
        "service.idle_cleaned": (
            "Nothing is playing now. Application posts were cleared"
        ),
        "service.profile_cleared": "Application posts cleared",
        "service.clear_error": "Cleanup: {error}",
        "sync.cleanup_failed": (
            "Could not remove {count} post(s). "
            "They were retained for another cleanup attempt."
        ),
        "tray.sync_now": "Synchronize now",
        "tray.clear": "Clear application posts",
        "tray.settings": "Settings…",
        "tray.language_error": "Could not save the interface language. {error}",
        "tray.open_log": "Open log",
        "tray.open_data": "Open data folder",
        "tray.restart": "Restart",
        "tray.exit": "Exit",
        "tray.resume": "Resume",
        "tray.pause": "Pause",
        "tray.active": "Synchronization active",
        "tray.inactive": "Synchronization stopped",
        "tray.synced": "Synchronized",
        "tray.sync_error": "Synchronization error",
        "tray.cleanup_done": "Cleanup complete",
        "tray.setup_open": "The settings window is already open.",
        "tray.setup_title": "Settings",
        "tray.setup_open_error": "Could not open settings",
        "tray.setup_restart": (
            "The application will restart automatically after the settings are saved."
        ),
        "tray.restart_wait": "Save or close the settings window first.",
        "tray.restart_wait_title": "Restart postponed",
        "tray.stop_timeout": (
            "Background operations are still stopping. Try again in a few seconds."
        ),
        "tray.stop_timeout_title": "Shutdown still in progress",
        "tray.setup_discarded": (
            "Changes were not saved; the application resumed with the old settings."
        ),
        "tray.setup_closed": "Settings closed",
        "tray.restart_error": "Restart failed",
        "app.already_running": "The application is already running",
    },
}


def normalize_language(value: str) -> Language:
    match value:
        case "en" | "uk" | "ru":
            return value
        case _:
            return DEFAULT_LANGUAGE


def translate(key: str, language: LanguageSetting, **values: object) -> str:
    resolved = normalize_language(language() if callable(language) else language)
    template = _TRANSLATIONS[resolved].get(key)
    if template is None:
        template = _TRANSLATIONS[DEFAULT_LANGUAGE].get(key, key)
    return template.format(**values)


def translation_keys(language: Language) -> frozenset[str]:
    return frozenset(_TRANSLATIONS[language])
