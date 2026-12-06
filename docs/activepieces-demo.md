# Демонстрация доставки в Activepieces

## Настройка выдачи после согласования

1. Импортируй [access_request_demo_delivery.json](../activepieces/access_request_demo_delivery.json) в Activepieces. В **Catch Webhook** заполни значение заголовка `X-AccessFlow-Demo-Token` отдельным секретом, например результатом `openssl rand -hex 32`. Опубликуй flow.
2. Укажи в `.env` для DEV или `docker/.env.prod` для стенда две переменные. В `ACCESSFLOW_DEMO_DELIVERY_URL` вставь внутренний адрес `http://activepieces/api/v1/webhooks/<flow-id>/sync`. В `ACCESSFLOW_DEMO_DELIVERY_SECRET` укажи значение из шага 1.
3. Пересобери ERPNext, перезапусти контейнеры с новым окружением и выполни миграцию. Для стенда команды идут с `STAGE=prod` по [инструкции обновления](docker.md#обновления-и-данные). Убедись, что планировщик ERPNext запущен.
4. Создай заявку на Jira и GitLab с одним согласующим и согласуй её в Telegram. В карточке заявки обнови страницу и посмотри колонку **Демонстрационная выдача**. Встроенные ожидания Mock Server дают Jira HTTP 200 и GitLab HTTP 503. Путь строится по имени из справочника **Access Service** с учётом регистра.

Для автоприёмки запусти `make test-up` и импортируй тот же flow в тестовый Activepieces на `http://localhost:18081`. После публикации запиши ID flow в `TEST_DEMO_FLOW_ID`, а секрет триггера в `TEST_DEMO_DELIVERY_SECRET` в отдельном файле `docker/.env.test`. Выполни `make test-up` и `make STAGE=test test-demo-delivery`. Тестовый ERPNext обращается к Activepieces внутри проекта `ef-accessflow-test`.

## Работа с Mock Server

На ВМ запускай команды из `/opt/EF-AccessFlow`. Для локального DEV убери `STAGE=prod`, для изолированного стенда используй `STAGE=test`. `mock-response` и `mock-requests` выполняются через контейнер Activepieces, поэтому оба сервиса должны быть запущены.

Перед демонстрацией задай GitLab ответ HTTP 503. После первой неудачной доставки переключи его на HTTP 200.

```sh
make STAGE=prod mock-response SERVICE=GitLab STATUS=503
make STAGE=prod mock-response SERVICE=GitLab STATUS=200
```

Переключение ответа применяется к новым HTTP-запросам. Чтобы повторно отправить вебхук, открой заявку под `System Manager`, нажми **Повторить доставку** и выбери GitLab. После завершения обнови карточку. У обеих строк будет состояние «Доставлен». История решения содержит одну запись. [Контракт выдачи](integrations.md#демонстрационные-вебхуки-для-внешних-сервисов)

Для другого сервиса укажи его точное имя из **Access Service** в `SERVICE` и нужный HTTP-код от 200 до 599 в `STATUS`.

Чтобы посмотреть журнал вебхуков одной заявки, подставь её номер в `REQUEST`.

```sh
make STAGE=prod mock-requests REQUEST=AR-00010
```

После ручного повтора ожидаются одна строка Jira с HTTP 200 и две строки GitLab с HTTP 503 и 200. У обеих попыток GitLab совпадают `delivery_id` и `Idempotency-Key`. Для отклонённой заявки журнал пуст.

| Что сделать | Команда |
| --- | --- |
| Проверить состояние | `make STAGE=prod ps SERVICE=mockserver` |
| Читать журнал контейнера | `make STAGE=prod logs SERVICE=mockserver FOLLOW=1 TAIL=50` |
| Перезапустить с начальными ответами | `make STAGE=prod restart SERVICE=mockserver` |

Перезапуск очищает журнал запросов и возвращает начальные ответы из конфигурации. Сверь журнал заявки перед перезапуском. В DEV панель доступна на `http://localhost:1080/mockserver/dashboard` при стандартном порте. На ВМ Mock Server доступен внутри Compose.

## Изолированная проверка сценария с несколькими получателями

Автопрогон подаёт в тестовый flow событие `Approved`, настраивает ответы Mock Server и сверяет поступившие запросы и итоговые состояния. Для входа и адресов получателей используется [тестовый образец](../tests/activepieces/delivery.example.json).

## Ручная настройка flow

1. В тестовом проекте Activepieces создай flow с триггером **Webhook → Catch Webhook**. В тестовом образце `services` содержит список получателей, а `id`, `employee` и `duration_days` передаются дальше в HTTP body.
2. Настрой маршруты по значениям из `services`. Для `GitLab` отправляй POST на `/accessflow-test/gitlab`, для `Jira` — на `/accessflow-test/jira`. Базовый URL должен быть доступен воркеру Activepieces. Подставляй поля из `recipient_body` и имя текущего получателя в `service`.
3. В **HTTP → Send HTTP request** задай **Timeout** в 2 секунды и **On Failure → Continue flow on all errors**. Проверь эти настройки в установленной версии piece. Успешный HTTP-ответ даёт `delivered`, отказ, временная ошибка и тайм-аут дают `failed`. Обрабатывай каждого выбранного получателя и включай в итог только сервисы из входного события. [Настройки HTTP piece](https://github.com/activepieces/activepieces/blob/main/packages/pieces/core/http/src/lib/actions/send-http-request-action.ts)
4. В конце добавь **Webhook → Return Response** из того же piece, выбери JSON и **Flow Execution → Stop**, затем верни HTTP 200 с итогом. Например, для частичного сбоя ответ выглядит так:

   ```json
   {"deliveries":{"GitLab":"failed","Jira":"delivered"}}
   ```

5. Опубликуй flow и возьми URL синхронного вебхука с окончанием `/sync`. В интерфейсе **Runs** можно открыть конкретный запуск, просмотреть HTTP-шаги и итоговый ответ. После проверки сохрани экспорт и перечисли необходимые connections. [Сборка flow](https://www.activepieces.com/docs/flows/building-flows) · [Webhook Return Response](https://github.com/activepieces/activepieces/blob/main/packages/pieces/core/webhook/src/lib/actions/return-response.ts)

## Запуск тестов

Нужны Python 3.10+, опубликованный flow и изолированный тестовый стек. Во время прогона тесты создают и удаляют ожидания своего префикса `/accessflow-test/`. Запускай их последовательно и используй этот префикс только для тестов. [Mock Server в Docker](https://www.mock-server.com/where/docker.html)

```sh
make STAGE=test test-delivery FLOW_ID=your-flow-id
```

Подставь ID опубликованного flow вместо `your-flow-id`. Make берёт адреса Activepieces и Mock Server из тестового проекта. Если вход защищён заголовками, передай их через `ACCESSFLOW_DELIVERY_HEADERS` как JSON-объект со строковыми значениями. Альтернативный образец передаётся через `ACCESSFLOW_DELIVERY_FIXTURE`. В образце `$request_id` заменяется уникальным ID заявки, `$services` — списком получателей, `$service` — именем текущего получателя. [Изолированный тестовый стенд](testing.md#изолированный-тестовый-стенд)

| Сценарий | Mock Server | Проверяемый итог |
| --- | --- | --- |
| Один сервис | GitLab отвечает HTTP 200 | Есть запрос к GitLab, у него `delivered`. Запроса к Jira нет. |
| Частичный сбой | GitLab отвечает HTTP 403, Jira — HTTP 200 | Оба запроса дошли до адресатов. У GitLab `failed`, у Jira `delivered`. |
| Временная недоступность | GitLab отвечает HTTP 503 | Запрос дошёл до адресата, итог `failed`. |
| Тайм-аут | GitLab задерживает ответ на 5 секунд | Запрос дошёл до адресата, итог `failed`. |

## Ручная приёмка

На демонстрационном стенде оператор заранее задаёт ответы Mock Server. Проверяющий создаёт заявку на два сервиса в ERPNext и согласует её в Telegram. В интерфейсе он сверяет `Approved`, автора и время решения, затем открывает результаты доставки и видит «Доставлен» у одного получателя и «Ошибка» у другого. Вторую заявку он отклоняет и проверяет, что доставка для неё отсутствует. Состояние «Ожидает отправки» проверяется до первой попытки на стенде с управляемой доставкой.

Автотесты этого набора покрывают шаг доставки в изоляции. Проверки транзакций ERPNext, событий `Pending` и `Rejected`, Telegram и повторной обработки описаны в [матрице сценариев](testing.md#матрица-сценариев).
