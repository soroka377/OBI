"""Интерфейс бота «Ясень»: Telegram или консоль.

Запуск:
    python bot.py            — Telegram-бот (нужен BOT_TOKEN в .env)
    python bot.py --console  — разговор в консоли, без Telegram (для тестов и защиты без интернета)

Команды:
    /start  — начать заново
    /report — сводка по журналу (F7; в Telegram — только для ADMIN_ID)
    /reply <номер обращения> <текст> — волонтёр отвечает пользователю (только ADMIN_ID)
"""

import os
import sys
import time

from dotenv import load_dotenv

load_dotenv()  # читаем .env до импорта агента: там LLM_PROVIDER и ключи

import journal  # noqa: E402
from agent import Agent  # noqa: E402

CATEGORY_NAMES = journal.CATEGORY_NAMES


def volunteer_note(reply, text):
    """Сообщение волонтёру о передаче обращения."""
    mark = "🔴 СРОЧНО. " if reply.urgent else ""
    return (
        f"{mark}Обращение №{reply.case_id}\n"
        f"Категория: {CATEGORY_NAMES.get(reply.category, reply.category)}\n"
        f"Причина: {reply.handoff_reason}\n"
        f"Сообщение: {text[:500]}\n\n"
        f"Ответить: /reply {reply.case_id} ваш текст"
    )


# ---------------------------------------------------------------------------
# Консоль
# ---------------------------------------------------------------------------

def run_console():
    agent = Agent()
    print(agent.start("console").text)
    print("(Android / iPhone. Выход — пустая строка два раза или Ctrl+C. /report — отчёт.)\n")
    empty_in_row = 0
    while True:
        try:
            text = input("Вы: ")
        except (EOFError, KeyboardInterrupt):
            break
        if text.strip() == "/report":
            print(journal.build_report(), "\n")
            continue
        if text.strip() == "/start":
            print("Ясень:", agent.start("console").text, "\n")
            continue
        empty_in_row = empty_in_row + 1 if not text.strip() else 0
        if empty_in_row >= 2:
            break
        started = time.time()
        reply = agent.handle("console", text)
        print(f"Ясень: {reply.text}")
        if reply.handoff:
            print(f"   [волонтёру: №{reply.case_id}, {reply.handoff_reason}]")
        print(f"   ({time.time() - started:.1f} с)\n")


# ---------------------------------------------------------------------------
# Telegram
# ---------------------------------------------------------------------------

def run_telegram():
    import telebot
    from telebot import types

    token = os.getenv("BOT_TOKEN")
    if not token:
        sys.exit("Нет BOT_TOKEN в .env. Скопируйте .env.example в .env и впишите токен от @BotFather.")
    admin_id = os.getenv("ADMIN_ID", "").strip()
    admin_id = int(admin_id) if admin_id.lstrip("-").isdigit() else None

    # threaded=False: сообщения обрабатываются по одному. Для одного дежурного центра хватает,
    # и журнал не пишут два потока сразу (а у GigaChat Freemium и так один поток).
    bot = telebot.TeleBot(token, threaded=False)
    agent = Agent()
    case_chats = {}  # номер обращения → чат пользователя (только в памяти, не в журнале)

    def keyboard(kind):
        markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
        if kind == "platform":
            markup.row("Android", "iPhone")
            markup.row("Не знаю, какой")
        else:
            markup.row("Получилось", "Не получилось")
            markup.row("Позвать волонтёра")
        return markup

    @bot.message_handler(commands=["start"])
    def on_start(message):
        reply = agent.start(message.chat.id)
        bot.send_message(message.chat.id, reply.text, reply_markup=keyboard(reply.buttons))

    @bot.message_handler(commands=["report"])
    def on_report(message):
        if message.chat.id != admin_id:
            bot.send_message(message.chat.id, "Эта команда только для волонтёров центра.")
            return
        bot.send_message(message.chat.id, journal.build_report())

    @bot.message_handler(commands=["reply"])
    def on_reply(message):
        if message.chat.id != admin_id:
            return
        parts = message.text.split(maxsplit=2)
        if len(parts) < 3 or not parts[1].isdigit():
            bot.send_message(message.chat.id, "Формат: /reply номер_обращения текст")
            return
        case_id = int(parts[1])
        chat_id = case_chats.get(case_id)
        if chat_id is None:
            bot.send_message(message.chat.id, f"Не знаю, кто писал обращение №{case_id} (бот перезапускался?).")
            return
        bot.send_message(chat_id, f"Ответ волонтёра:\n{parts[2]}")
        journal.log_event(case_id, "volunteer_replied", action="передал человеку")
        bot.send_message(message.chat.id, "Отправлено.")

    @bot.message_handler(content_types=["text"])
    def on_text(message):
        started = time.time()
        try:
            reply = agent.handle(message.chat.id, message.text)
        except Exception as error:  # бот не должен падать ни при какой ошибке
            print(f"[bot] ошибка агента: {error!r}")
            bot.send_message(message.chat.id, "Извините, что-то пошло не так. "
                                              "Напишите ещё раз или нажмите «Позвать волонтёра».")
            return
        bot.send_message(message.chat.id, reply.text, reply_markup=keyboard(reply.buttons))
        if reply.handoff:
            case_chats[reply.case_id] = message.chat.id
            if admin_id:
                try:
                    bot.send_message(admin_id, volunteer_note(reply, message.text))
                except Exception as error:
                    print(f"[bot] не удалось уведомить волонтёра: {error!r}")
        if reply.case_id:
            print(f"[bot] обращение №{reply.case_id}: {reply.category}, {time.time() - started:.1f} с")

    @bot.message_handler(content_types=["photo", "voice", "video", "sticker", "document", "audio"])
    def on_other(message):
        bot.send_message(message.chat.id, "Я пока понимаю только текст. Напишите, пожалуйста, вопрос словами.")

    print("Бот «Ясень» запущен. Остановить — Ctrl+C.")
    bot.infinity_polling(timeout=20, long_polling_timeout=20)


if __name__ == "__main__":
    if "--console" in sys.argv:
        run_console()
    else:
        run_telegram()
