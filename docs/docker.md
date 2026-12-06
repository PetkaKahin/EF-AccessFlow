# Docker-окружение AccessFlow

## Уровни конфигурации

| Уровень | Что включает |
| --- | --- |
| `base` | ERPNext/Frappe, Activepieces Community, Mock Server, их базы, очереди, тома и проверки готовности. Порты хоста не публикуются. |
| `dev` | Локальные веб-интерфейсы и порт Mock Server для тестов. Проект Compose `ef-accessflow-dev`, настройки в `.env`. |
| `test` | Изолированный Compose-проект `ef-accessflow-test`, отдельные порты и настройки в `docker/.env.test`. |
| `prod` | Отдельный проект Compose `ef-accessflow-prod`. Интерфейсы ERPNext и Activepieces привязаны к loopback для HTTPS-прокси на хосте. Mock Server доступен в сети Docker. Настройки в `docker/.env.prod`. |

Compose выбирает слой `dev` по умолчанию. Проверить общий слой отдельно можно командой `docker compose --env-file .env -f docker/compose.base.yml config --quiet`. У `dev`, `test` и `prod` собственные БД, очереди и тома. Для параллельного запуска DEV и PROD выбери разные порты ERPNext и Activepieces. Слой `test` использует отдельные порты и настройки. [Запуск изолированных тестов](testing.md#изолированный-тестовый-стенд)

## Раскладка файлов

| Путь | Назначение |
| --- | --- |
| `docker-compose.yml` | Точка входа. Подключает `base` и слой из `ACCESSFLOW_STAGE`. |
| `makefile` | Инициализация, запуск, диагностика и тесты. `STAGE=prod` выбирает окружение для стенда. |
| `env.example` | Шаблон настроек и закреплённые версии образов. |
| `.env`, `docker/.env.prod` | Настройки и сгенерированные секреты. Исключены из Git и контекста сборки. |
| `.gitignore`, `.dockerignore` | Исключения для секретов и локальных артефактов. |
| `docker/` | Слои `compose.base.yml`, `compose.dev.yml`, `compose.prod.yml` и скрипты инициализации. |
| `docs/` | Документация архитектуры, окружения, интеграций и тестирования. |

## Первый запуск DEV

Нужны Docker Engine, Docker Compose с поддержкой `include` (2.20.3+), GNU Make, OpenSSL и curl. Образы и совместимые зависимости заданы в `env.example`. За основу взята версия ERPNext 16, Activepieces работает с PostgreSQL и Redis. [Модули Compose](https://docs.docker.com/compose/how-tos/multiple-compose-files/include/) · [Frappe Docker](https://github.com/frappe/frappe_docker) · [Activepieces Docker Compose](https://www.activepieces.com/docs/install/options/docker-compose)

```sh
make init
make smoke
```

`make init` создаёт `.env` с правами `0600`, запускает сервисы и ждёт их готовности. Контейнер `erpnext-init` после запуска MariaDB и Redis создаёт сайт `accessflow.localhost` и устанавливает ERPNext. Загрузка образов и установка нового сайта могут занять несколько минут. Статус `Exited (0)` означает успешное завершение. При повторном запуске используются те же секреты и тома.

| Компонент | Адрес с хоста в DEV | Адрес между контейнерами |
| --- | --- | --- |
| ERPNext | `http://localhost:8080` | `http://erpnext-frontend:8080` |
| Activepieces | `http://localhost:8081` | `http://activepieces` |
| Mock Server | `http://localhost:1080/mockserver/dashboard` | `http://mockserver:1080` |

В ERPNext войди как `Administrator` с паролем из `ERPNEXT_ADMIN_PASSWORD` в `.env`. В Activepieces создай первого пользователя через веб-интерфейс. Для разработки и приёмки нужны отдельные учётные записи. `make init` собирает образ с `access_flow` и устанавливает приложение на сайт. Демонстрационные записи и импорт flow добавляются по мере реализации. [Настройка flow и автопроверка](activepieces-demo.md)

Для доступа к ERPNext с другого устройства в локальной сети задай `ERPNEXT_BIND_ADDRESS` в `.env` равным локальному IPv4-адресу хоста и выполни `make up`. Открывай ERPNext по этому адресу и порту `ERPNEXT_PORT` также на самом хосте. По умолчанию ERPNext доступен на `127.0.0.1`.

### Первая заявка

1. В ERPNext под администратором найди `User` и создай активного пользователя, который будет согласующим.
2. Найди `Employee` и заведи сотрудника, которому нужен доступ. Если он также будет заявителем, свяжи его запись `Employee` с отдельной учётной записью через `User ID` и назначь этой учётной записи роль `Access Flow Requester`.
3. Найди `Access Service`, создай сервис, например Jira, и выбери согласующего в поле `Approver`.
4. Найди `Access Request`, нажми **New**, выбери сотрудника, добавь Jira в таблицу `Services` и выбери срок в поле `Access Duration`. Укажи число дней, дату и время окончания либо выбери доступ до ручного отключения. После сохранения проверь `Pending` и автоматически выбранного согласующего. Если у выбранных сервисов разные ответственные, отправь отдельные заявки.

### Язык интерфейса и администратор

- **ERPNext/Frappe.** Русский перевод входит в образ. Инициализация нового сайта включает запись **Language → ru**. Если на ранее созданном сайте русский отсутствует, открой список **Language**, найди запись `ru`, установи **Enabled**, сохрани и обнови страницу. Для языка сайта по умолчанию выбери **System Settings → Language → Русский**. Для отдельной учётной записи выбери язык в её карточке **User** и войди заново. Встроенный логин `Administrator` закреплён в Frappe. [Настройка языка ERPNext](https://docs.frappe.io/erpnext/set-language) · [Встроенные пользователи Frappe](https://github.com/frappe/frappe/blob/v16.61.0/frappe/core/doctype/user/user.py#L722-L727)
- **Activepieces.** После входа выбери **Account Settings → Language → Русский**. Если редактор был открыт до обновления, перезагрузи страницу с очисткой кеша через `Ctrl+Shift+R`. Русский словарь в версии `0.94.0-hotfix.1` частичный, для остальных строк используется английский. Для входа используется email. [Русский словарь Activepieces](https://github.com/activepieces/activepieces/blob/0.94.0-hotfix.1/packages/web/public/locales/ru/translation.json)

Сервис `activepieces-locale-init` в слое `base` копирует статические ресурсы официального образа и добавляет встроенный `ru` в список языков и меню. В `dev` и `prod` Activepieces запускается из того же официального образа и читает подготовленные ресурсы из тома `activepieces-web-assets`, подключённого для чтения. Патч рассчитан на версию образа из `env.example`. При её обновлении проверь запуск, меню языка и журнал `make logs SERVICE=activepieces-locale-init`. [Скрипт подготовки русского интерфейса](../docker/scripts/patch-activepieces-ru.mjs)

## Настройка слоя PROD

После [первого запуска PROD](../README.md#развёртывание-prod-на-ubuntu-2204) настрой HTTPS на хосте. Например, установи Caddy по инструкции для Ubuntu, замени оба имени в примере на свои и добавь блоки в `/etc/caddy/Caddyfile`. Убедись, что DNS указывает на ВМ и входящие TCP-порты 80 и 443 доступны. [Установка Caddy](https://caddyserver.com/docs/install#debian-ubuntu-raspbian) · [Автоматическая настройка HTTPS](https://caddyserver.com/docs/automatic-https)

```caddyfile
erp.example.com {
    reverse_proxy 127.0.0.1:8080
}

flows.example.com {
    reverse_proxy 127.0.0.1:8081
}
```

Caddy сохраняет исходный `Host`, добавляет `X-Forwarded-Proto` и проксирует WebSocket. При изменении `ERPNEXT_PORT` или `ACTIVEPIECES_PORT` в `docker/.env.prod` обнови соответствующий порт в Caddyfile. [Документация reverse_proxy](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy)

```sh
sudo caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
sudo systemctl reload caddy
curl -fsS https://erp.example.com/api/method/ping
curl -fsS https://flows.example.com/api/v1/health
```

ERPNext должен вернуть `pong`, Activepieces — успешный HTTP-ответ. Это проверяет DNS, TLS и маршрутизацию до приложений. `make STAGE=prod smoke` проверяет стек с самой ВМ, включая Mock Server внутри Compose. Адрес Activepieces должен совпадать с `AP_FRONTEND_URL`. При смене адреса обнови настройки и повторно зарегистрируй уже настроенный Telegram-вебхук. [Activepieces Docker Compose](https://www.activepieces.com/docs/install/options/docker-compose)

### Внешний Caddy и nginx на ВМ

Если TLS завершает внешний Caddy, в блоках ERPNext и Activepieces на nginx добавь `listen <внутренний-IP-ВМ>:8080;` и `listen <внутренний-IP-ВМ>:8081;` соответственно. Укажи в `proxy_pass` адреса Compose `http://127.0.0.1:8080` и `http://127.0.0.1:8081`. При использовании одних и тех же портов указывай в `listen` конкретный адрес интерфейса ВМ, поскольку на loopback эти порты уже заняты Docker. Разреши входящие соединения к этим портам с адреса, с которого ВМ получает запросы Caddy.

Настрой в Caddy отдельный публичный адрес для каждого приложения и укажи для него соответствующий HTTP-адрес ВМ. В nginx сохрани исходный `Host`, передай `X-Forwarded-Proto: https` для входов, обслуживающих HTTPS через Caddy, и проксируй WebSocket с заголовками `Upgrade` и `Connection`. [Caddy reverse_proxy](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy) · [Проксирование WebSocket в nginx](https://nginx.org/en/docs/http/websocket.html)

После `sudo nginx -t` и `sudo systemctl reload nginx` проверь оба входа со стороны Caddy. Подставь внутренний IP ВМ и публичные имена приложений.

```sh
curl -fsS --max-time 10 -H 'Host: erp.example.com' http://192.0.2.10:8080/api/method/ping
curl -fsS --max-time 10 -H 'Host: flows.example.com' http://192.0.2.10:8081/api/v1/health
```

Ожидаются HTTP 200 и ответы `{"message":"pong"}` и `{"status":"Healthy"}`. Затем повтори оба запроса по публичным HTTPS-адресам, чтобы проверить маршруты через Caddy.

### ERPNext и Activepieces на одном домене

Если внешний Caddy уже отправляет запросы общего HTTPS-домена в nginx на ВМ, маршрутизацию можно настроить в этом nginx. ERPNext доступен на корне, а `/ERPNext/` перенаправляет на корень. Activepieces работает под `/Activepieces/`, включая API и вебхуки.

1. Установи [конфигурацию маршрутов](../docker/nginx/shared-domain.conf) командой `sudo install -m 0644 docker/nginx/shared-domain.conf /etc/nginx/snippets/ef-accessflow-shared-domain.conf`. Добавь `include /etc/nginx/snippets/ef-accessflow-shared-domain.conf;` в блок `server`, который принимает запросы от Caddy и проксирует корень на ERPNext. Конфигурация использует стандартные loopback-порты из `compose.prod.yml` и модуль nginx `ngx_http_sub_module`.
2. Выполни `sudo nginx -t` и `sudo systemctl reload nginx`.
3. В `docker/.env.prod` задай `AP_FRONTEND_URL=https://access.example.com/Activepieces` со своим доменом. Примени настройку командой `make STAGE=prod up SERVICE=activepieces`. Скопируй новый URL из опубликованного flow при повторной регистрации существующего Telegram-вебхука.

Проверь ответы через публичный домен.

```sh
curl -fsSL --max-time 10 https://access.example.com/ERPNext/api/method/ping
curl -fsS --max-time 10 https://access.example.com/Activepieces/api/v1/health
```

Открой оба приложения в браузере. Для Activepieces проверь, что форма входа или первичной регистрации загружается, переходы и фоновые запросы сохраняют префикс `/Activepieces/`, редактор подключается к `/Activepieces/api/socket.io/`, а опубликованный flow показывает URL вебхука под `/Activepieces/api/v1/webhooks/`. Подстановки путей в интерфейсе рассчитаны на сборку `0.94.0-hotfix.1`. При обновлении образа сверь подстановки с новой сборкой и повтори браузерную проверку.

## Повседневные команды

| Команда | Назначение |
| --- | --- |
| `make config` | Проверить модель Compose. |
| `make ps` | Посмотреть состояние контейнеров, включая `erpnext-init`. |
| `make up SERVICE=activepieces` | Применить настройки и дождаться готовности Activepieces. Без `SERVICE` запускается весь стек. |
| `make start SERVICE=mockserver` | Запустить существующий контейнер. |
| `make stop SERVICE=mockserver` | Остановить контейнер с сохранением данных. |
| `make restart SERVICE=mockserver` | Перезапустить контейнер. |
| `make logs SERVICE=activepieces FOLLOW=1 TAIL=50` | Показать последние 50 строк журнала и следить за новыми записями. |
| `make mock-response SERVICE=GitLab STATUS=200` | Задать код ответа для GitLab в Mock Server. |
| `make mock-requests REQUEST=AR-00010` | Показать HTTP-ответы и ключи доставки по заявке. |
| `make logs SERVICE=erpnext-init` | Проверить завершение первичной установки. |
| `make logs SERVICE=activepieces` | Посмотреть запуск, миграции и ошибки Activepieces. |
| `make smoke` | Проверить Frappe ping, здоровье API Activepieces и Mock Server. |
| `make STAGE=prod telegram-webhook` | Зарегистрировать [настроенный вебхук Telegram](integrations.md#настройка-бота-на-стенде) из `docker/.env.prod`. |
| `make erpnext-doctor` | Проверить планировщик и рабочие очереди ERPNext. |
| `make STAGE=test test-delivery FLOW_ID=your-flow-id` | Проверить опубликованный тестовый flow с параметрами из [инструкции](activepieces-demo.md#запуск-тестов). |
| `make down` | Остановить контейнеры с сохранением томов. |

Если порт занят, измени соответствующий `*_PORT` в файле окружения и повтори запуск. При ошибке установки ERPNext сначала посмотри журнал `erpnext-init`. Дополнительные параметры Docker Compose к PROD передавай с `ACCESSFLOW_STAGE=prod docker compose --env-file docker/.env.prod`.

## Обновления и данные

Файлы сайта, MariaDB, очередь ERPNext, PostgreSQL и очередь Activepieces находятся в именованных томах. Сохраняй резервные копии вне репозитория и храни соответствующий файл окружения вместе с зашифрованной копией. Активные подключения Activepieces зависят от `AP_ENCRYPTION_KEY`. Базы сохраняют свои первоначальные пароли после инициализации, поэтому для ротации нужно обновить учётные данные в самой БД.

Для копии ERPNext выполни `make STAGE=prod erpnext-backup`, затем скопируй полученные файлы за пределы Compose. Для копии PostgreSQL Activepieces выполни `make STAGE=prod activepieces-backup > /путь/к/резервным-копиям/activepieces.dump`. Восстановление проверяй в отдельном проекте Compose с соответствующим ключом шифрования Activepieces. [Bench Backup](https://docs.frappe.io/framework/user/en/bench/reference/backup) · [pg_dump](https://www.postgresql.org/docs/16/app-pgdump.html)

Обновляй образы после создания резервной копии и сверки инструкции версии. Для действующего PROD-стенда после обновления репозитория запусти сборку и миграцию из корня проекта.

```sh
make STAGE=prod up
make STAGE=prod erpnext-migrate
make STAGE=prod erpnext-doctor
make STAGE=prod smoke
```

`ERPNEXT_IMAGE` задаёт базовый образ ERPNext, поверх которого собирается образ с приложением `access_flow`. Миграция использует имя сайта из `ERPNEXT_SITE`. Для очистки кеша сайта выполни `make STAGE=prod erpnext-clear-cache`. [Bench Migrate](https://docs.frappe.io/framework/user/en/bench/reference/migrate) · [Сборка образа с приложениями](https://frappe.github.io/frappe_docker/02-setup/02-build-setup.html)

При создании сайта Compose включает Frappe Scheduler. Если он выключен на уже установленном стенде, выполни `make STAGE=prod erpnext-enable-scheduler`. Планировщик нужен для повторной доставки затронутых уведомлений после восстановления Activepieces.
