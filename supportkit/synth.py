"""Generate tickets for the fictional store Harrowmint. Same seed, same tickets.

Some messages avoid the obvious keywords or mix two topics on purpose, so sorting is not trivially perfect.
"""
import argparse
import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

# type: (weight, median handling minutes, {language: [(subject, body), ...]})
MIX = {
    "order_status": (27, 5.0, {
        "en": [("Where is my order {o}?", "Hi, I ordered last week and nothing has come yet."), ("Order {o}", "Any news on this? It was supposed to be here by Friday."), ("tracking not updating", "The tracking page has shown the same status for days. Order {o}."), ("Still waiting", "It has been over a week. Can you check {o}?")],
        "pl": [("Gdzie jest moje zamówienie {o}?", "Dzień dobry, minął tydzień i nic nie przyszło."), ("Paczka {o}", "Śledzenie stoi w miejscu od kilku dni."), ("Zamówienie {o}", "Miało być w piątek. Co się dzieje?")],
        "ru": [("Где мой заказ {o}?", "Здравствуйте, прошла неделя, ничего нет."), ("Посылка {o}", "Трек не обновляется несколько дней."), ("Заказ {o}", "Обещали в пятницу. Есть новости?")]}),
    "return_request": (14, 6.0, {
        "en": [("Return", "I would like to return the bowls from {o}, they do not suit my kitchen."), ("Can I send it back?", "The tablecloth is not the shade I expected. Order {o}."), ("Exchange for a bigger size", "Can I swap the pan from {o} for the 28 cm one?")],
        "pl": [("Zwrot zamówienia {o}", "Chcę zwrócić obrus, jak to zrobić?"), ("Wymiana", "Czy mogę wymienić patelnię na większą? {o}")],
        "ru": [("Возврат {o}", "Хочу вернуть скатерть, как это сделать?"), ("Обмен", "Можно поменять сковороду на большую? {o}")]}),
    "product_question": (9, 4.5, {
        "en": [("Dishwasher safe?", "Can the stoneware bowls go in the dishwasher?"), ("Cast iron pan", "Does it work on an induction hob?"), ("Question about the carafe", "Will it hold a full bottle of wine?")],
        "pl": [("Zmywarka", "Czy miski można myć w zmywarce?"), ("Patelnia żeliwna", "Czy działa na indukcji?")],
        "ru": [("Посудомойка", "Можно ли мыть миски в посудомойке?"), ("Чугунная сковорода", "Подходит для индукции?")]}),
    "damaged_item": (9, 9.0, {
        "en": [("Arrived broken", "Two bowls from {o} were shattered in the box."), ("Wrong item", "I ordered the green one and got the blue one. {o}"), ("Very disappointed", "Opened {o} and there are pieces everywhere.")],
        "pl": [("Uszkodzona przesyłka {o}", "Karafka przyszła pęknięta."), ("Zły kolor", "Zamówiłam zielony, a jest niebieski. {o}")],
        "ru": [("Пришло разбитым {o}", "Две миски разбиты."), ("Не тот цвет", "Заказывала зелёный, пришёл синий. {o}")]}),
    "refund_status": (8, 6.0, {
        "en": [("Refund not received", "I sent the parcel back ten days ago, where is my money? {o}"), ("Money back?", "When will I see the refund for {o}?")],
        "pl": [("Kiedy zwrot pieniędzy? {o}", "Odesłałam towar tydzień temu, pieniądze nie wróciły.")],
        "ru": [("Когда вернут деньги? {o}", "Отправила товар неделю назад, деньги не пришли.")]}),
    "order_change": (7, 5.0, {
        "en": [("Cancel my order {o}", "I ordered by mistake, please cancel."), ("Wrong address", "I put my old address on {o}. Can you change it?")],
        "pl": [("Anulowanie {o}", "Proszę anulować zamówienie."), ("Zmiana adresu", "Podałem stary adres w {o}.")],
        "ru": [("Отмена заказа {o}", "Отмените, пожалуйста, заказ."), ("Неправильный адрес", "Указала старый адрес в {o}.")]}),
    "shipping_info": (6, 3.5, {
        "en": [("Do you ship to Norway?", "I could not find it at checkout."), ("Shipping cost", "How much is delivery to Austria?")],
        "pl": [("Koszt dostawy", "Ile kosztuje wysyłka do Czech?")], "ru": [("Доставка", "Вы доставляете в Литву? Сколько стоит доставка?")]}),
    "discount_code": (5, 4.0, {
        "en": [("Discount code not working", "WELCOME10 gives an error."), ("Forgot my promo code", "Can you apply it to {o} now?")],
        "pl": [("Kod rabatowy nie działa", "WELCOME10 pokazuje błąd.")], "ru": [("Промокод не работает", "WELCOME10 выдаёт ошибку.")]}),
    "invoice_request": (3, 5.0, {
        "en": [("Invoice for {o}", "Please send a VAT invoice to our company.")], "pl": [("Faktura {o}", "Proszę o fakturę na firmę, NIP w załączniku.")], "ru": [("Инвойс {o}", "Пришлите, пожалуйста, инвойс на компанию.")]}),
    "payment_issue": (3, 7.0, {
        "en": [("Paid twice?", "My bank shows two charges for {o}."), ("Card declined", "The payment fails every time.")], "pl": [("Płatność BLIK", "Pobrało środki, a nie mam potwierdzenia.")], "ru": [("Оплата не прошла", "Деньги списали, подтверждения нет.")]}),
    "stock_availability": (3, 3.0, {
        "en": [("Back in stock?", "When will the green carafe be available again?")], "pl": [("Dostępność", "Kiedy obrus będzie znowu na stanie?")], "ru": [("Наличие", "Когда графин появится в наличии?")]}),
    "warranty_claim": (2, 10.0, {
        "en": [("Warranty", "The enamel started peeling after 7 months. {o}")], "pl": [("Reklamacja {o}", "Emalia odpada po 7 miesiącach.")], "ru": [("Гарантия {o}", "Эмаль отслаивается через 7 месяцев.")]}),
    "account_access": (1.5, 3.5, {
        "en": [("Cannot log in", "The password reset email never arrives.")], "pl": [("Logowanie", "Nie mogę się zalogować, hasło nie działa.")], "ru": [("Не могу войти", "Письмо для сброса пароля не приходит.")]}),
    "serious_complaint": (0.7, 18.0, {
        "en": [("Legal action", "If this is not solved this week I am contacting my lawyer. {o}")], "pl": [("Sprawa trafi do UOKiK", "Czekam na odpowiedź do jutra. {o}")], "ru": [("Обращаюсь к юристу", "Жду ответа до завтра. {o}")]}),
    "privacy_request": (0.3, 15.0, {
        "en": [("GDPR request", "Please delete all my data.")], "pl": [("RODO", "Proszę o usunięcie moich danych osobowych.")], "ru": [("Персональные данные", "Прошу удалить мои данные.")]}),
    "other": (1.5, 4.0, {
        "en": [("Collaboration", "We are a design blog and would love to feature you."), ("Hello", "Are you hiring?")], "pl": [("Współpraca", "Prowadzę bloga o wnętrzach, zapraszam do kontaktu.")], "ru": [("Сотрудничество", "Веду блог об интерьере, напишите мне.")]}),
}
LANG_WEIGHTS = {"en": 50, "pl": 35, "ru": 15}


def generate(start, days, per_month, seed=7):
    rng = random.Random(seed)
    keys, weights = list(MIX), [m[0] for m in MIX.values()]
    tickets = []
    for i in range(round(per_month * days / 30.44)):
        key = rng.choices(keys, weights)[0]
        _, median, texts = MIX[key]
        lang = rng.choices(list(LANG_WEIGHTS), list(LANG_WEIGHTS.values()))[0]
        subject, body = rng.choice(texts[lang])
        order = f"HM-{rng.randint(20000, 99999)}"
        tickets.append({"created": start + timedelta(minutes=rng.randrange(days * 1440)), "type": key, "language": lang,
                        "template": [subject, body], "subject": subject.format(o=order), "body": body.format(o=order), "from": f"customer{i}@mail.example",
                        "minutes": round(median * rng.lognormvariate(0, 0.45), 1),
                        "channel": rng.choices(["email", "chat", "instagram"], [70, 22, 8])[0],
                        "status": "spam" if rng.random() < 0.02 else "closed"})
    tickets.sort(key=lambda t: t["created"])
    for n, t in enumerate(tickets):
        t["id"] = str(500001 + n)
    return tickets


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", default="data/synthetic")
    p.add_argument("--per-month", type=int, default=2600)
    args = p.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    tickets = generate(datetime(2026, 9, 1), 91, args.per_month)
    with open(out / "tickets.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Ticket ID", "Created at", "Subject", "Message", "Channel", "Status", "Handle time (min)"])
        w.writerows([t["id"], t["created"].isoformat(sep=" "), t["subject"], t["body"], t["channel"], t["status"], t["minutes"]] for t in tickets)
    sample = random.Random(1).sample([t for t in tickets if t["status"] != "spam"], 300)
    with open(out / "labels.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "type"])
        w.writerows([t["id"], t["type"]] for t in sample)
    print(f"wrote {len(tickets):,} tickets and 300 labels to {out}")


if __name__ == "__main__":
    main()
