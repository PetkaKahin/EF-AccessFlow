# Интеграции и вебхуки

## Привязка Telegram

1. Администратор открывает карточку пользователя ERPNext и выбирает **Telegram → Выдать ссылку Telegram**. Ссылка действует 15 минут. Администратор отправляет её согласующему лично.
2. Согласующий открывает ссылку и нажимает **Запустить** в личном чате бота. ERPNext связывает Telegram ID отправителя с выбранной администратором учётной записью и погашает ссылку. Один Telegram ID может быть связан с одной учётной записью ERPNext.
3. Для перепривязки администратор выдаёт новую ссылку. Предыдущая неиспользованная ссылка сразу истекает. Старый аккаунт сохраняет привязку до подтверждения новой ссылки или до действия **Отключить Telegram**. После смены аккаунта кнопки старого сообщения теряют силу, а ожидающие заявки отправляются на новый аккаунт.

Доступ к действиям карточки и обоим серверным методам проверяется по роли `System Manager`. ERPNext хранит хеш одноразового кода и срок действия. Механизм передачи ссылки и команда `/start` используют [deep links Telegram](https://core.telegram.org/bots/features#deep-linking).

## Уведомление о новой заявке

После фиксации `Pending` рабочий процесс ERPNext вызывает синхронный вебхук `access_request_notification`. ERPNext берёт согласующего, записанного в заявке при создании, и передаёт Activepieces его Telegram ID, текст и две кнопки. У каждой заявки один адресат. Пока у назначенного согласующего нет привязки, заявка ждёт отправки. Подтверждение привязки ставит в очередь ожидающие заявки этого пользователя.

При недоступности Activepieces или Telegram заявка остаётся в `Pending`. Если Frappe не получил HTTP 200 с `sent: true`, уведомление остаётся в `Retrying` и снова доступно для отправки через 30 секунд после завершения попытки. Планировщик проверяет очередь раз в минуту. При остановке фонового процесса посреди попытки действует двухминутная блокировка. Успешная отправка исключает уведомление из очереди для текущей привязки Telegram.

Если Telegram принял сообщение, а ответ потерялся, согласующий может получить повтор. Обе копии содержат один и тот же идентификатор действия, а ERPNext фиксирует только первое допустимое решение.

## Решение из Telegram

Flow `telegram_update_handler` передаёт `message` и `callback_query` в ERPNext. Доступ к методу `access_flow.telegram.apply_update` требует API-токен учётной записи с ролью `Access Flow Integration` и совпадение заголовка `X-Telegram-Bot-Api-Secret-Token`. Личность берётся из `from.id`, а действие и ID заявки — из данных кнопки. [Telegram Bot API](https://core.telegram.org/bots/api#callbackquery)

ERPNext проверяет личный чат, текущую привязку, токен кнопки, назначенного согласующего и статус. Статус, автор, время и запись в истории фиксируются в одной транзакции. Блокировки строки привязки и заявки сериализуют смену аккаунта и конкурентные решения.

После подтверждения ERPNext Activepieces отправляет ответ и убирает кнопки из обработанного сообщения. Если Telegram отклонил обновление сообщения, уже зафиксированное решение сохраняется. [Telegram Bot API](https://core.telegram.org/bots/api#editmessagereplymarkup)

Telegram возвращает один ответ HTTP 400 для просроченного или недействительного ID нажатия. При точном совпадении этого ответа в `answerCallbackQuery` Worker отмечает шаг как пропущенный с `skipped: "callback_query_expired_or_invalid"`. Сценарий продолжает обновление кнопок. Остальные ошибки возвращаются в Activepieces с исходным HTTP-статусом. [Код Telegram Bot API](https://github.com/tdlib/telegram-bot-api/blob/master/telegram-bot-api/Client.cpp#L139-L141)

## Настройка бота на стенде

1. После обновления репозитория собери контейнеры ERPNext с приложением и выполни миграцию сайта. Проверь, что Frappe Scheduler запущен. [Миграция и данные](docker.md#обновления-и-данные)
2. Создай отдельного пользователя ERPNext с ролью `Access Flow Integration` и выпусти для него API Key и API Secret. Этой роли достаточно для вызова обработчика Telegram.
3. Заполни параметры Telegram в `.env` для DEV или `docker/.env.prod` для PROD. При обновлении существующего окружения добавь недостающие переменные из `env.example`. `make env` генерирует секреты для нового файла. Для существующего файла сгенерируй два значения отдельно командой `openssl rand -hex 32`.

   | Ключ | Значение |
   | --- | --- |
   | `TELEGRAM_BOT_USERNAME` | Имя бота без `@` |
   | `TELEGRAM_BOT_TOKEN` | Токен BotFather для регистрации вебхука и подключения Telegram Bot в Activepieces |
   | `TELEGRAM_WEBHOOK_SECRET` | Секрет заголовка входящего вебхука Telegram |
   | `TELEGRAM_DELIVERY_SECRET` | Секрет заголовка вебхука доставки из ERPNext |
   | `TELEGRAM_UPDATES_URL` | HTTPS-адрес вебхука, который регистрируем в Telegram. По умолчанию это публичный адрес `telegram_update_handler` с окончанием `/sync`. На общем домене путь начинается с `/Activepieces/api/v1/webhooks/` |
   | `TELEGRAM_DELIVERY_URL` | Внутренний URL `http://activepieces/api/v1/webhooks/<flow-id>/sync` для `access_request_notification` |

4. В Activepieces импортируй [уведомление](../activepieces/access_request_notification.json) и [обработчик Telegram](../activepieces/telegram_update_handler.json). Экспорты проверены на Activepieces `0.94.0-hotfix.1` с Webhook `0.1.45`, Telegram Bot `0.9.4`, HTTP `0.13.5`. Создай одно подключение **Telegram Bot** со значением `TELEGRAM_BOT_TOKEN` и выбери его в обоих сценариях. В шаге **Validate update in ERPNext** укажи заголовок `Authorization` формата `token API_KEY:API_SECRET`.
5. Укажи `TELEGRAM_DELIVERY_SECRET` в триггере `access_request_notification`, а `TELEGRAM_WEBHOOK_SECRET` — в триггере `telegram_update_handler`. Опубликуй оба flow и подставь их URL в `TELEGRAM_DELIVERY_URL` и `TELEGRAM_UPDATES_URL`. Используй выделенный проект Activepieces с доступом операторов интеграции. Сохранённые в настройках потока HTTP-заголовки и секреты вебхуков могут попасть в экспорт.
6. Выполни `make STAGE=prod up`, чтобы ERPNext получил обновлённое окружение, и `make STAGE=prod telegram-webhook`. Вторая команда проверяет имя бота и регистрирует HTTPS-вебхук для событий `message` и `callback_query`. Токен передаётся только контейнеру регистрации. [Telegram setWebhook](https://core.telegram.org/bots/api#setwebhook)
7. Выдай тестовому согласующему ссылку в ERPNext. Открой её в Telegram, затем создай две заявки от другого пользователя. Согласуй одну, отклони другую и проверь статус и запись в истории ERPNext. [Сценарии приёмки](testing.md)

## Исходящие запросы через Cloudflare Worker

Если ВМ не может подключиться к `api.telegram.org:443`, исходящие запросы можно отправлять через HTTPS-реле. Activepieces и команда регистрации обращаются к Worker, а он вызывает Telegram Bot API. Входящие события по умолчанию идут на опубликованный `telegram_update_handler`. При тайм-аутах доставки Telegram можно [перенести входящий вебхук на Worker](#входящий-вебхук-через-cloudflare-worker). [Workers Fetch](https://developers.cloudflare.com/workers/runtime-apis/fetch/) · [Telegram Bot API](https://core.telegram.org/bots/api)

1. Разверни [Worker](../cloudflare/telegram-relay/worker.mjs) из каталога `cloudflare/telegram-relay` командой `npx wrangler deploy`. Затем добавь три переменные типа **Secret** в настройках Worker или через `npx wrangler secret put ИМЯ`. [Cloudflare Worker Secrets](https://developers.cloudflare.com/workers/configuration/secrets/)

   | Секрет Worker | Значение |
   | --- | --- |
   | `TELEGRAM_BOT_TOKEN` | Токен BotFather |
   | `TELEGRAM_RELAY_SECRET` | Первый результат `openssl rand -hex 32`. Используется в действиях Activepieces |
   | `TELEGRAM_RELAY_ADMIN_SECRET` | Второй результат `openssl rand -hex 32`. Используется для проверки бота и регистрации вебхука |

2. На ВМ добавь `TELEGRAM_RELAY_URL=https://<worker>.<account>.workers.dev` и `TELEGRAM_RELAY_ADMIN_SECRET` в `docker/.env.prod`. Укажи `TELEGRAM_BOT_USERNAME` со своим ботом. При включённом реле токен бота хранится в Worker. Выполни `make STAGE=prod telegram-check`. Сообщение `Telegram reachable for @имя.` подтверждает оба участка маршрута. Команда выполняет только `getMe`.
3. Сгенерируй два файла для импорта командой `node activepieces/export-telegram-relay.mjs ./flows-relay.local`. Импортируй файлы с окончанием `.relay.json` в Activepieces. Настрой секреты вебхуков и авторизацию ERPNext по [инструкции выше](#настройка-бота-на-стенде). Действия **Telegram relay** используют HTTP с Bearer Token. В каждом действии замени `https://replace-me.invalid` на HTTPS-адрес Worker, сохрани путь метода из шаблона и вставь значение `TELEGRAM_RELAY_SECRET` в поле **Token**. В обработчике сохрани выражение, которое берёт имя метода из элемента цикла.
4. Опубликуй оба flow. Если импорты создали новые flow, обнови `TELEGRAM_UPDATES_URL` и `TELEGRAM_DELIVERY_URL` в `docker/.env.prod`, чтобы они указывали на опубликованные сценарии. Примени окружение ERPNext командой `make STAGE=prod up` и выполни `make STAGE=prod telegram-webhook`. Если запускаешь отдельные сервисы через Compose, включи `erpnext-frontend` в ту же команду, что и `erpnext-backend`, чтобы nginx обновил соединение после пересоздания backend. Проверь привязку и обе ветки решения.

Для исходящих вызовов Worker разрешает только методы отправки сообщений, ответа на кнопку, удаления клавиатуры и регистрации вебхука. Запросы к `/health` проверяют доступ до Worker, команда `telegram-check` проверяет ещё и обращение к Telegram. Секреты и адрес Worker в репозиторий не входят.

## Входящий вебхук через Cloudflare Worker

При тайм-аутах на прямом маршруте Telegram обращается к Worker, а Worker передаёт событие в опубликованный flow через существующий публичный адрес Activepieces. Управлять внешним Caddy для этого не требуется. Worker пропускает только POST с секретом вебхука и подтверждает доставку после успешного ответа Activepieces. При ошибке пересылки Worker возвращает HTTP 502, чтобы Telegram мог повторить доставку. [Telegram setWebhook](https://core.telegram.org/bots/api#setwebhook)

1. Разверни обновлённый Worker. Добавь секрет `TELEGRAM_UPDATES_UPSTREAM_URL` со старым адресом `TELEGRAM_UPDATES_URL` и секрет `TELEGRAM_WEBHOOK_SECRET` с тем же значением, которое указано в Activepieces и `docker/.env.prod`.
2. Сохрани прямой адрес flow для отката. На ВМ укажи в `docker/.env.prod` новый `TELEGRAM_UPDATES_URL=https://<worker>.<account>.workers.dev/api/v1/webhooks/telegram/sync` и выполни `make STAGE=prod telegram-webhook`. Регистрация сохраняет события в очереди Telegram.
3. Нажми кнопку в тестовой заявке. В Activepieces должен появиться запуск обработки события, а в ERPNext должны обновиться статус и история. Для возврата к прямой доставке восстанови прежний `TELEGRAM_UPDATES_URL` и выполни ту же команду регистрации.

## Демонстрационные вебхуки для внешних сервисов

При первом переходе в `Approved` ERPNext сохраняет состояние `Waiting` в строках сервисов одной транзакцией с решением и историей. После фиксации транзакции каждая строка попадает в очередь. Планировщик подбирает ожидающие строки при перерыве в работе очереди. Существующие заявки без состояния выдачи сохраняют пустые поля.

ERPNext вызывает внутренний HTTPS или HTTP-вебхук Activepieces с заголовком `X-AccessFlow-Demo-Token`. Тело содержит `route` и `payload`. Flow отправляет `payload` в Mock Server на `/accessflow-demo/service-<закодированное-имя-сервиса>` и возвращает HTTP-статус получателя в поле `status`. В JSON передаются `id`, `employee`, `service`, `duration_type`, `duration_days`, `access_until` и `delivery_id`. Значение `delivery_id` — стабильный ID строки сервиса. Flow передаёт его в заголовке `Idempotency-Key`. Mock Server записывает каждую попытку. [Экспорт flow](../activepieces/access_request_demo_delivery.json)

До выполнения показываем «Ожидает отправки», при HTTP 2xx Mock Server — «Доставлен», при отказе или тайм-ауте — «Ошибка». Если выполнение задачи прервалось в середине отправки, по истечении 90 секунд планировщик переводит строку в «Ошибка». В карточке согласованной заявки пользователь с ролью `System Manager` может выбрать сбойный сервис и нажать **Повторить доставку**. Повторная попытка использует тот же идентификатор доставки. Остальные строки и запись о решении сохраняются. Настройка и проверка описаны в [демонстрационном сценарии Activepieces](activepieces-demo.md).


## Перенос сценариев Activepieces

Сценарии, маршруты и подключения должны настраиваться через интерфейс Activepieces. Для каждого реализованного flow фиксируем путь к экспорту, совместимые версии, необходимые connections, имена настроек и порядок импорта, привязки окружения, публикации и проверочного запуска. Экспорт и тестовые образцы данных храним без токенов, паролей и персональных данных. Импорт проверяем в отдельном проекте Activepieces.
