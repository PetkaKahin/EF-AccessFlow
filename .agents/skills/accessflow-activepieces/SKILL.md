---
name: accessflow-activepieces
description: Создавать, разбирать и переносить сценарии Activepieces для Telegram, ERPNext и демонстрационных вебхуков AccessFlow.
---

# Activepieces в AccessFlow

- Открой нужный раздел [интеграций](../../../docs/integrations.md), экспорт flow и документацию установленной версии piece или триггера. Сначала проверь штатные шаги Activepieces.
- Для новой заявки получи актуальные данные согласующего из ERPNext. Для Telegram update проверь подлинность входа и используй Telegram ID инициатора из поля `from.id` подлинного update. ERPNext связывает его с пользователем и решает, разрешён ли переход. Подтверждай решение в Telegram по результату ERPNext, затем обновляй кнопки.
- Доставляй демонстрационные вебхуки после подтверждённого `Approved`. Проверяй маршруты получателей в Mock Server, повтор входного события и разные ответы. Ошибки доставки отражай отдельно от результата согласования.
- Экспортируй flow без секретов и данных окружения. При изменении flow проверь импорт в чистый проект, привязку connections, публикацию и безопасную повторную обработку.

[Activepieces Docker Compose](https://www.activepieces.com/docs/install/options/docker-compose) · [Telegram Bot API](https://core.telegram.org/bots/api)
