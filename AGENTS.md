# EF-AccessFlow

Начинай с [карты документации](docs/README.md) и открывай только документы, разделы и скиллы, относящиеся к задаче. По спорному требованию сверяйся с [ТЗ](docs/TZ.md). При изменении кода проверяй документы по затронутому поведению, фактические точки входа и подходящие тесты.

Если требование спорно, непонятно или противоречиво, задай пользователю конкретный вопрос, останови всю работу по задаче и дождись ответа. Это касается и работы, которая от ответа не зависит. Возобновляй работу только после ответа. Зафиксируй договорённость по правилам [ведения проекта](docs/workflow.md).

Подключай нужный скилл по предмету изменения.

| Тема | Скилл |
| --- | --- |
| ERPNext, предметная модель, роли, отчёты, трекер | [accessflow-erpnext](.agents/skills/accessflow-erpnext/SKILL.md) |
| Custom App, серверная логика, HTTP API, миграции | [accessflow-frappe](.agents/skills/accessflow-frappe/SKILL.md) |
| Activepieces, Telegram, webhook, экспорт и импорт flow | [accessflow-activepieces](.agents/skills/accessflow-activepieces/SKILL.md) |
| ТЗ, спецификации, архитектура, инструкции | [accessflow-docs](.agents/skills/accessflow-docs/SKILL.md) |
| Compose, образы, запуск и диагностика | [accessflow-docker](.agents/skills/accessflow-docker/SKILL.md) |
| Сценарии, автотесты и приёмка | [accessflow-testing](.agents/skills/accessflow-testing/SKILL.md) |

ERPNext/Frappe владеет заявкой и решением, Activepieces доставляет и оркестрирует, Telegram служит интерфейсом согласующего, Mock Server имитирует получателей вебхуков после согласования. При изменении поведения добавь или обнови сценарии на затронутых уровнях. Веди статус задач и результаты проверок по факту.
