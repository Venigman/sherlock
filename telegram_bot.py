import os
import asyncio
import logging
from dotenv import load_dotenv
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters, ContextTypes

from sherlock_project.sherlock import sherlock
from sherlock_project.sites import SitesInformation
from sherlock_project.result import QueryStatus, QueryNotify, QueryResult

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
if not BOT_TOKEN:
    raise RuntimeError("TELEGRAM_BOT_TOKEN not set in .env file")


class SilentNotify(QueryNotify):
    def __init__(self):
        super().__init__()
        self.results = []

    def start(self, message=None):
        self.results = []

    def update(self, result):
        self.results.append(result)

    def finish(self, message=None):
        pass


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Привет! Отправь мне юзернейм, и я найду аккаунты на разных сайтах."
    )


async def search_username(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username = update.message.text.strip()

    if not username or len(username) > 100 or " " in username:
        await update.message.reply_text("Отправь один юзернейм без пробелов.")
        return

    msg = await update.message.reply_text(f"Ищу '{username}'... Это может занять минуту.")

    try:
        sites = SitesInformation(honor_exclusions=True)
        sites.remove_nsfw_sites()
        site_data = {site.name: site.information for site in sites}

        notify = SilentNotify()
        results = await asyncio.to_thread(
            sherlock, username, site_data, notify, timeout=30
        )

        found = []
        for site_name, data in results.items():
            status = data.get("status")
            if status and status.status == QueryStatus.CLAIMED:
                found.append(f"✅ {site_name}: {data['url_user']}")

        if found:
            header = f"Найдено {len(found)} аккаунтов для '{username}':\n\n"
            text = header + "\n".join(found)
            if len(text) > 4096:
                for i in range(0, len(text), 4096):
                    await update.message.reply_text(text[i:i+4096])
            else:
                await msg.edit_text(text)
        else:
            await msg.edit_text(f"Ничего не найдено для '{username}'.")

    except Exception as e:
        logger.error(f"Error searching for {username}: {e}")
        await msg.edit_text("Произошла ошибка при поиске. Попробуй позже.")


def main():
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, search_username))
    logger.info("Bot started")
    app.run_polling()


if __name__ == "__main__":
    main()
