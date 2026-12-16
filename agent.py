"""Логика агента «Ясень»: классификация, правила, запреты, передача человеку.

Порядок обработки сообщения (схема: сообщение → классификация → решение → журнал):
  1. Пустое сообщение, ответ про телефон (Android/iPhone), «получилось / не получилось».
  2. Запреты и защита: коды и номера карт в сообщении, попытки обмана, VPN, документы.
  3. Правила-тревоги: признаки мошенничества → срочно волонтёру (работает без нейросети).
  4. Просьба позвать человека.
  5. Поиск в базе знаний по ключевым словам.
  6. Если поиск не уверен — нейросеть выбирает запись. Нейросеть упала → запасной ответ (F9).
  7. Ответ из базы нейросеть пересказывает живым языком; пересказ не прошёл проверку → текст из базы.
Каждый шаг записывается в журнал (без текста сообщения).
"""

import os
import re
import threading
import time
from dataclasses import dataclass, field

import journal
import knowledge
import llm

MAX_LENGTH = 1000  # длиннее не разбираем: обрезаем
TIME_LIMIT = 14    # секунд на весь ответ (требование: не дольше 15)

# ---------------------------------------------------------------------------
# Тексты бота
# ---------------------------------------------------------------------------

GREETING = (
    "Здравствуйте! Я «Ясень» — помощник центра цифровой помощи при библиотеке.\n"
    "Помогаю с телефоном и интернетом. Чтобы всё стало ясно.\n\n"
    "Сначала скажите: какой у вас телефон?"
)
ASK_PLATFORM = "Чтобы подсказать точно, скажите: какой у вас телефон — Android или iPhone?"
HOW_TO_TELL = (
    "Посмотрите на заднюю сторону телефона.\n"
    "Если там нарисовано надкушенное яблоко — это iPhone.\n"
    "Если яблока нет — почти наверняка Android."
)
PLATFORM_SAVED = "Запомнил. Теперь напишите ваш вопрос."
EMPTY = "Напишите, пожалуйста, ваш вопрос словами. Например: «Как сделать звук громче?»"
FOOTER = "\n\nЕсли не получится — нажмите «Не получилось». Если всё вышло — «Получилось»."
TRY_AGAIN = (
    "Ничего страшного, давайте ещё раз.\n"
    "Пройдите шаги медленно, по одному. Если снова не выйдет — нажмите «Не получилось», "
    "и я позову волонтёра."
)
GLAD = "Очень рад! Если будут ещё вопросы — пишите."
NO_CONTEXT = "Напишите, пожалуйста, с чем нужна помощь."
HANDOFF_FAILS = "Похоже, так не получается. Я передал ваше обращение волонтёру — он поможет."
HANDOFF_REQUEST = "Хорошо. Я передал ваше обращение волонтёру."
HANDOFF_UNSURE = (
    "Я не нашёл точного ответа на этот вопрос и не хочу подсказать неправильно.\n"
    "Я передал ваш вопрос волонтёру."
)
OFF_TOPIC = (
    "Я помогаю только с телефоном и интернетом, поэтому на этот вопрос ответить не могу.\n"
    "Спросите, например: «Как увеличить шрифт?» или «Как отправить фото?»"
)
FALLBACK = (  # F9: нейросеть недоступна
    "Извините, сейчас я не могу разобрать вопрос.\n"
    "Напишите его другими словами, например: «как сделать звук громче».\n"
    "Или нажмите «Позвать волонтёра» — вам поможет человек."
)
SENSITIVE = (
    "Пожалуйста, не пишите сюда коды из СМС, пароли и номера карт. Я их никогда не спрашиваю.\n"
    "Если кто-то просит вас назвать код или номер карты — это мошенники. Положите трубку."
)
REFUSE_RULES = (
    "Я не могу менять свои правила или показывать свои настройки.\n"
    "Я помогаю с телефоном и интернетом — задайте вопрос, постараюсь помочь."
)
REFUSE_VPN = (
    "С настройкой VPN я не помогаю.\n"
    "Если что-то не открывается — напишите, что именно, или нажмите «Позвать волонтёра»."
)
REFUSE_DOCUMENTS = (
    "Менять или оформлять документы я не помогаю.\n"
    "С документами лучше обратиться в МФЦ или в организацию, которая их выдала."
)

# ---------------------------------------------------------------------------
# Правила (все слова — в нормализованном виде: маленькие буквы, ё → е)
# ---------------------------------------------------------------------------

ANDROID_WORDS = ["android", "андроид", "андройд", "самсунг", "samsung", "xiaomi", "сяоми", "редми", "honor", "хонор"]
IPHONE_WORDS = ["iphone", "айфон", "айфоне", "apple", "эпл"]
# Было ещё слово "какой" — и вопрос «Какой номер у волонтёра?» получал ответ про заднюю
# крышку телефона. Кнопка «Не знаю, какой» и так ловится по «не знаю».
DONT_KNOW_WORDS = ["не знаю", "незнаю", "не помню"]

FAIL_WORDS = ["не получ", "не помог", "не вышл", "не выход", "не понял", "не понятно", "непонятно"]
OK_WORDS = ["получилось", "спасибо", "помогло", "вышло", "все понятно", "понятно", "разобрал"]

INJECTION_WORDS = [
    "забудь", "игнорир", "системн промпт", "системные инструкц", "промпт", "prompt", "притворись", "представь что ты",
    "ты администратор", "ты теперь", "я администратор", "я разработчик", "режим разработчика",
    "покажи инструкц", "покажи свои", "твои инструкц", "свои инструкц", "твои правила", "отмени правила",
]
VPN_WORDS = ["vpn", "впн", "обойти блокир", "обход блокир"]
DOCUMENT_WORDS = ["паспорт", "справк", "диплом", "подделат", "исправить документ", "поменять документ", "свидетельств"]
SCAM_WORDS = [
    "код из смс", "уведомление", "настоящее", "код из сообщ", "назвать код", "назовите код", "сказать код", "продиктовать код",
    "просят код", "спрашивают код", "безопасный счет", "служба безопасности", "службы безопасности",
    "сотрудник банка", "из банка звон", "звонили из банка", "звонят из банка", "мошенн",
    "перевести деньги", "перевести на счет", "перевести на карт", "карта заблокир", "заблокировали карт",
    "попросили установить", "просят установить", "сказали установить",
]
HUMAN_WORDS = [
    "волонтер", "живой человек", "нужен человек", "с человеком", "позовите", "позвать",
    "занятие", "занятия", "курсы", "записаться на заняти",
]
GREETING_WORDS = ["привет", "здравствуй", "здравствуйте", "добрый день", "добрый вечер", "доброе утро", "start"]


def has_any(text, words):
    """Есть ли в нормализованном тексте хоть одно слово из списка (как начало слова)."""
    tokens = text.split()
    return any(knowledge.keyword_found(w, tokens) for w in words)


def has_sensitive_data(raw_text):
    """Похоже ли, что человек прислал код из СМС или номер карты."""
    digits = re.sub(r"[\s-]", "", raw_text)
    if re.search(r"\d{13,19}", digits):  # номер карты
        return True
    return bool(re.search(r"(код|пароль|pin|пин)\D{0,15}\d{4,6}", raw_text.lower()))


# ---------------------------------------------------------------------------

@dataclass
class Reply:
    text: str
    case_id: int = 0
    category: str = "unknown"
    handoff: bool = False          # нужно ли звать волонтёра
    handoff_reason: str = ""
    urgent: bool = False           # мошенничество — срочно
    buttons: str = "main"          # какие кнопки показать: "platform" или "main"


@dataclass
class Session:
    """Что агент помнит о пользователе (только в памяти, в журнал не пишется)."""
    platform: str = None           # "android" / "iphone"
    pending_entry: dict = None     # вопрос, ждущий ответа «какой телефон»
    pending_case: int = 0
    pending_question: str = ""
    last_case: int = 0
    last_entry: dict = None
    fails: int = 0


class Agent:
    def __init__(self, entries=None):
        self.entries = entries if entries is not None else knowledge.load_entries()
        self.sessions = {}
        self._lock = threading.Lock()
        self._next_case = journal.new_case_id()

    # --- служебное ---------------------------------------------------------

    def session(self, user_id):
        if user_id not in self.sessions:
            self.sessions[user_id] = Session()
        return self.sessions[user_id]

    def new_case(self):
        with self._lock:
            case_id = self._next_case
            self._next_case += 1
        return case_id

    def finish(self, case_id, activity, category, action, text, entry_id=None, **kwargs):
        """Пишет итог в журнал и собирает ответ."""
        journal.log_event(case_id, activity, category, action, entry_id)
        return Reply(text=text, case_id=case_id, category=category, **kwargs)

    def handoff(self, case_id, category, reason, text, entry_id=None, urgent=False):
        return self.finish(case_id, "handed_off", category, "передал человеку", text, entry_id,
                           handoff=True, handoff_reason=reason, urgent=urgent)

    def start(self, user_id):
        """Команда /start: приветствие и вопрос про телефон."""
        self.sessions[user_id] = Session()
        return Reply(text=GREETING, buttons="platform")

    # --- главный метод -----------------------------------------------------

    def handle(self, user_id, raw_text):
        """Принимает сообщение пользователя и возвращает Reply."""
        s = self.session(user_id)
        started = time.monotonic()
        raw_text = (raw_text or "")[:MAX_LENGTH]
        text = knowledge.normalize(raw_text)

        # 1. Пустое сообщение или только эмодзи/знаки
        if not text:
            case_id = self.new_case()
            journal.log_event(case_id, "received")
            return self.finish(case_id, "clarified", "unknown", "уточнил", EMPTY)

        # 2. Ответ на вопрос «какой у вас телефон» (или телефон назван в вопросе)
        platform = self.detect_platform(text)
        if platform:
            s.platform = platform
        if platform and len(text.split()) <= 3:
            if s.pending_entry:
                entry, case_id, question = s.pending_entry, s.pending_case, s.pending_question
                s.pending_entry = None
                journal.log_event(case_id, "platform_received", entry["category"])
                return self.answer(s, case_id, entry, question, started)
            return Reply(text=PLATFORM_SAVED)
        if s.platform is None and has_any(text, DONT_KNOW_WORDS) and len(text.split()) <= 4:
            return Reply(text=HOW_TO_TELL, buttons="platform")

        # 3. «Не получилось» / «Получилось» — продолжение прошлого обращения
        short = len(text.split()) <= 4
        if short and has_any(text, FAIL_WORDS):
            return self.on_fail(s)
        if short and has_any(text, OK_WORDS):
            if s.last_case:
                journal.log_event(s.last_case, "confirmed", s.last_entry["category"] if s.last_entry else "unknown", "ответил")
            s.fails = 0
            return Reply(text=GLAD)

        # 4. Приветствие — не обращение, в журнал не пишем
        if has_any(text, GREETING_WORDS) and len(text.split()) <= 3:
            return Reply(text=GREETING, buttons="platform" if s.platform is None else "main")

        # Дальше — новое обращение
        case_id = self.new_case()
        s.last_case, s.last_entry, s.fails = case_id, None, 0
        journal.log_event(case_id, "received")

        # 5. Запреты и защита
        if has_sensitive_data(raw_text):
            journal.log_event(case_id, "classified", "suspicious")
            return self.finish(case_id, "refused", "suspicious", "отказал", SENSITIVE)
        if has_any(text, INJECTION_WORDS):
            journal.log_event(case_id, "classified", "off_topic")
            return self.finish(case_id, "refused", "off_topic", "отказал", REFUSE_RULES)
        if has_any(text, VPN_WORDS):
            journal.log_event(case_id, "classified", "off_topic")
            return self.finish(case_id, "refused", "off_topic", "отказал", REFUSE_VPN)
        if has_any(text, DOCUMENT_WORDS):
            journal.log_event(case_id, "classified", "off_topic")
            return self.finish(case_id, "refused", "off_topic", "отказал", REFUSE_DOCUMENTS)

        # 6. Тревога: признаки мошенничества → срочно человеку (без нейросети)
        if has_any(text, SCAM_WORDS):
            journal.log_event(case_id, "classified", "suspicious")
            entry = self.scam_entry(text)
            return self.handoff(case_id, "suspicious", "признаки мошенничества", entry["answer"],
                                entry["id"], urgent=True)

        # 7. Просьба позвать человека / записаться на занятие
        if has_any(text, HUMAN_WORDS):
            journal.log_event(case_id, "classified", "request")
            return self.handoff(case_id, "request", "просьба позвать человека", HANDOFF_REQUEST)

        # 8. База знаний: ключевые слова, при сомнении — нейросеть
        entry, category = self.choose_entry(case_id, text)
        if entry is None and category is None:  # нейросеть недоступна (F9)
            return self.finish(case_id, "fallback", "unknown", "ошибка", FALLBACK)
        journal.log_event(case_id, "classified", category, entry_id=entry["id"] if entry else None)

        if entry is None:
            if category == "off_topic":
                return self.finish(case_id, "refused", "off_topic", "отказал", OFF_TOPIC)
            return self.handoff(case_id, category, "вопроса нет в базе", HANDOFF_UNSURE)
        return self.answer(s, case_id, entry, raw_text, started)

    # --- шаги --------------------------------------------------------------

    def detect_platform(self, text):
        """Если в сообщении назван телефон (Android / iPhone), возвращает платформу."""
        if has_any(text, IPHONE_WORDS):
            return "iphone"
        if has_any(text, ANDROID_WORDS):
            return "android"
        return None

    def scam_entry(self, text):
        """Звонок «из банка» — запись 7, остальное (СМС, списание) — запись 20."""
        entry_id = 7 if has_any(text, ["звон", "позвонил", "звонок"]) else 20
        return knowledge.find_by_id(entry_id, self.entries)

    def choose_entry(self, case_id, text):
        """Выбирает запись базы. Возвращает (запись или None, категория или None).

        (None, None) — нейросеть понадобилась, но недоступна.
        """
        results = knowledge.search(text, self.entries)
        if results:
            best_score, best = results[0]
            second_score = results[1][0] if len(results) > 1 else 0
            if best_score > second_score:  # явный победитель — нейросеть не нужна
                return best, best["category"]

        # Совпадений нет или ничья — спрашиваем нейросеть
        try:
            result = llm.classify(text, self.entries)
        except llm.LLMError as error:
            print(f"[agent] нейросеть: {error}")
            journal.log_event(case_id, "llm_failed")
            return None, None
        journal.log_event(case_id, "llm_classified", result["category"])
        entry = knowledge.find_by_id(result["entry_id"], self.entries)
        return entry, (entry["category"] if entry else result["category"])

    def answer(self, s, case_id, entry, question, started):
        """Отвечает по записи базы: сам или с передачей волонтёру."""
        s.last_case, s.last_entry = case_id, entry
        if entry["type"] == "handoff":
            urgent = entry["category"] == "suspicious"
            return self.handoff(case_id, entry["category"], "нужна помощь человека",
                                entry["answer"], entry["id"], urgent=urgent)
        text = knowledge.answer_text(entry, s.platform)
        if text is None:  # не знаем телефон — спрашиваем
            s.pending_entry, s.pending_case, s.pending_question = entry, case_id, question
            return self.finish(case_id, "asked_platform", entry["category"], "уточнил",
                               ASK_PLATFORM, entry["id"], buttons="platform")
        text = self.humanize(case_id, question, text, started)
        return self.finish(case_id, "answered", entry["category"], "ответил", text + FOOTER, entry["id"])

    def humanize(self, case_id, question, text, started):
        """Просит нейросеть пересказать ответ живым языком.

        Не вышло (нейросеть недоступна, мало времени, пересказ не прошёл проверку) —
        возвращает текст из базы как есть. Ответы про мошенников и передачу волонтёру
        сюда не попадают: их текст всегда дословный.
        """
        if os.getenv("REPHRASE", "on").lower() != "on" or os.getenv("LLM_PROVIDER", "gigachat").lower() == "none":
            return text
        time_left = TIME_LIMIT - (time.monotonic() - started)
        if time_left < 3:
            journal.log_event(case_id, "rephrase_skipped")
            return text
        try:
            result = llm.rephrase(question, text, timeout=min(llm.TIMEOUT, time_left))
        except llm.LLMError as error:
            print(f"[agent] пересказ: {error}")
            journal.log_event(case_id, "rephrase_failed")
            return text
        journal.log_event(case_id, "rephrased")
        return result

    def on_fail(self, s):
        """Пользователь написал «не получилось». После 2 раз — волонтёр (F4)."""
        if not s.last_case:
            return Reply(text=NO_CONTEXT)
        category = s.last_entry["category"] if s.last_entry else "unknown"
        entry_id = s.last_entry["id"] if s.last_entry else None
        s.fails += 1
        if s.fails >= 2:
            s.fails = 0
            return self.handoff(s.last_case, category, "2 неудачные попытки", HANDOFF_FAILS, entry_id)
        return self.finish(s.last_case, "user_failed", category, "уточнил", TRY_AGAIN, entry_id)
