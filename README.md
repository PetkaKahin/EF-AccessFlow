# EF-AccessFlow

Стенд для разработки и демонстрации согласования заявок на доступ через ERPNext, Activepieces и Telegram.

## Запуск DEV

```sh
make init
make smoke
```

При первом запуске `make init` создаёт локальный `.env` с паролями и ключами. Команды для слоёв `base`, `dev`, `test` и `prod` описаны в [документации Docker](docs/docker.md).

## Запуск тестов

```sh
make test-up
make STAGE=test test-access
make STAGE=test test-telegram-recovery
```

Тестовый стек использует отдельные базы и настройки. Первый запуск создаёт пустой тестовый сайт. [Порты, подготовка flow и команды проверки](docs/testing.md#изолированный-тестовый-стенд)

## Развёртывание PROD на Ubuntu 22.04

1. Установи Docker Engine с плагинами Compose и Buildx, а также `git`, `make`, `openssl` и `curl`. Проверь доступ к Docker командами `docker info` и `docker compose version`. Нужен Compose 2.20.3 или новее. [Установка Docker на Ubuntu](https://docs.docker.com/engine/install/ubuntu/)
2. Клонируй репозиторий и создай настройки PROD.

   ```sh
   git clone --branch main https://github.com/PetkaKahin/EF-AccessFlow.git
   cd EF-AccessFlow
   make STAGE=prod env
   ```

3. Для отдельных имён направь DNS на публичный IP ВМ и задай в `docker/.env.prod` адрес Activepieces, например `AP_FRONTEND_URL=https://flows.example.com`. Если внешний Caddy уже направляет общий домен на ВМ, используй [схему с одним доменом](docs/docker.md#erpnext-и-activepieces-на-одном-домене) и URL вида `https://access.example.com/Activepieces`. Для чистого стенда используй сгенерированные ключи и пароли.
4. Запусти стек.

   ```sh
   make STAGE=prod config
   make STAGE=prod init
   make STAGE=prod smoke
   ```

5. Настрой HTTPS-прокси на ВМ. Готовый пример для Caddy и команды проверки есть в [настройке слоя PROD](docs/docker.md#настройка-слоя-prod).
6. Открой ERPNext по HTTPS и войди как `Administrator` с паролем из `ERPNEXT_ADMIN_PASSWORD` в `docker/.env.prod`. В Activepieces создай первую учётную запись. Для настройки с нуля следуй шагам [создания первой заявки](docs/docker.md#первая-заявка) и [демонстрации доставки](docs/activepieces-demo.md).

## Сервисы и учётные записи

| Сервис       | Адрес в DEV                                                      | Логин и данные для входа                                                                                           |
| ------------ | ---------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| ERPNext      | [localhost:8080](http://localhost:8080)                          | `Administrator`. Пароль в `ERPNEXT_ADMIN_PASSWORD` в локальном `.env`.                                             |
| Activepieces | [localhost:8081](http://localhost:8081)                          | Email и пароль, заданные при создании первой учётной записи в браузере. Отображаемое имя можно задать как `Admin`. |
| Mock Server  | [Панель Mock Server](http://localhost:1080/mockserver/dashboard) | Панель DEV доступна на localhost без отдельного логина.                                                            |

Технические учётные записи баз доступны внутри Docker. MariaDB использует `root` и `ERPNEXT_DB_ROOT_PASSWORD`, PostgreSQL для Activepieces использует `activepieces` и `AP_POSTGRES_PASSWORD`. Значения для DEV лежат в `.env`, для стенда PROD — в `docker/.env.prod`.

## Язык и демонстрационные данные

В ERPNext русский доступен в **System Settings → Language**. Настройки языка сайта, отдельного пользователя и Activepieces описаны в [документации Docker](docs/docker.md#язык-интерфейса-и-администратор).

Тестовые данные для вебхуков GitLab и Jira находятся в [образце доставки](tests/activepieces/delivery.example.json). После установки `access_flow` учётные записи заявителя и согласующего, сотрудников и сервисы можно создать в ERPNext. Для согласования в Telegram импортируй два сценария в Activepieces, подключи бота и выдай согласующему одноразовую ссылку из карточки пользователя. [Настройка Telegram](docs/integrations.md#настройка-бота-на-стенде)

Для показа выдачи доступа после согласования импортируй отдельный сценарий доставки в Mock Server. [Настройка демонстрации](docs/activepieces-demo.md#настройка-выдачи-после-согласования)

[Карта документации](docs/README.md)
