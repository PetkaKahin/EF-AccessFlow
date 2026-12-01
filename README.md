# EF-AccessFlow

Стенд для разработки и демонстрации согласования заявок на доступ через ERPNext, Activepieces и Telegram.

## Запуск DEV

```sh
make init
make smoke
```

При первом запуске `make init` создаёт локальный `.env` с паролями и ключами. Команды для слоёв `base`, `dev` и `prod` описаны в [документации Docker](docs/docker.md).

## Сервисы и учётные записи

| Сервис       | Адрес в DEV                                                      | Логин и данные для входа                                                                                           |
| ------------ | ---------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| ERPNext      | [localhost:8080](http://localhost:8080)                          | `Administrator`. Пароль в `ERPNEXT_ADMIN_PASSWORD` в локальном `.env`.                                             |
| Activepieces | [localhost:8081](http://localhost:8081)                          | Email и пароль, заданные при создании первой учётной записи в браузере. Отображаемое имя можно задать как `Admin`. |
| Mock Server  | [Панель Mock Server](http://localhost:1080/mockserver/dashboard) | Панель DEV доступна на localhost без отдельного логина.                                                            |

Технические учётные записи баз доступны внутри Docker. MariaDB использует `root` и `ERPNEXT_DB_ROOT_PASSWORD`, PostgreSQL для Activepieces использует `activepieces` и `AP_POSTGRES_PASSWORD`. Значения для DEV лежат в `.env`, для стенда PROD — в `docker/.env.prod`.

## Язык и демонстрационные данные

В ERPNext русский доступен в **System Settings → Language**. Настройки языка сайта, отдельного пользователя и Activepieces описаны в [документации Docker](docs/docker.md#язык-интерфейса-и-администратор).

Тестовые данные для вебхуков GitLab и Jira находятся в [образце доставки](tests/activepieces/delivery.example.json). Учётные записи заявителя и согласующего, записи сотрудников и привязка Telegram появятся при установке `access_flow` и подготовке демонстрационного стенда. [Ручная настройка и проверка flow](docs/activepieces-demo.md)

[Карта документации](docs/README.md)
