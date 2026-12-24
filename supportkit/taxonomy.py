"""Request types shared by the X-ray, the agent and the evals.

`fit` says how far a type can be automated with a person approving replies:
  automate - answered from the knowledge base plus an order lookup
  assist   - a draft helps, but someone has to check photos, stock or a payment
  human    - never drafted beyond an acknowledgement
Patterns are word stems in EN, PL and RU, matched at the start of a word.
"""
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class RequestType:
    key: str
    name: str
    fit: str
    why: str
    patterns: tuple


def _t(key, name, fit, why, *patterns):
    return RequestType(key, name, fit, why, patterns)


TYPES = {t.key: t for t in [
    _t("order_status", "Where is my order", "automate", "Order lookup plus tracking policy",
       r"where is my (order|parcel|package)", r"track", r"not arrived", r"hasn.t arrived", r"still waiting", r"parcel", r"when will .{0,20}(arrive|come)",
       r"gdzie jest", r"paczk", r"przesyłk", r"nie dotar", r"śledzen", r"status zam",
       r"где (мой|моя|посылка|заказ)", r"посылк", r"трек", r"отслед", r"не пришл", r"не пришёл", r"не пришел", r"статус заказ"),
    _t("shipping_info", "Delivery cost and countries", "automate", "Answer is fixed policy",
       r"do you (ship|deliver)", r"shipping (cost|to|time)", r"delivery (cost|time)", r"how much is (shipping|delivery)",
       r"koszt (dostawy|wysyłki)", r"wysyłacie", r"dostarczacie", r"ile (kosztuje|trwa) (dostawa|wysyłka)", r"wysyłk",
       r"доставляете", r"стоимость доставки", r"сколько (стоит|идёт|идет|длится) доставка", r"доставк"),
    _t("return_request", "Return an item", "automate", "Return terms and link are fixed policy",
       r"return", r"send (it|them) back", r"exchange", r"zwrot", r"zwróci", r"odesła", r"wymian", r"wymieni",
       r"вернуть", r"возврат", r"обмен"),
    _t("refund_status", "Where is my refund", "automate", "Refund timing is policy; status is a lookup",
       r"refund", r"money back", r"zwrot (pieni|środk)", r"pieniądze", r"zwrotu pieni",
       r"возврат(а)? (денег|средств)", r"деньги", r"вернули деньг"),
    _t("damaged_item", "Damaged, wrong or missing item", "assist", "Someone has to look at the photo",
       r"broken", r"damaged", r"cracked", r"shattered", r"wrong (item|product|colou?r|size)", r"missing", r"chipped",
       r"uszkodz", r"pęknię", r"rozbi", r"stłucz", r"zbit", r"zły (produkt|kolor)", r"brakuje", r"nie ten",
       r"разби", r"повреж", r"трещин", r"не тот", r"не хватает", r"сломан", r"скол"),
    _t("order_change", "Change or cancel an order", "assist", "Someone has to make the change in the shop",
       r"cancel", r"change (the |my )?(address|order|delivery)", r"wrong address", r"anulowa", r"zmieni(ć|c) (adres|zam)", r"zmian(a|ę) adres", r"zły adres",
       r"отмен", r"изменить (адрес|заказ)", r"поменять адрес", r"неправильный адрес", r"сменить адрес"),
    _t("payment_issue", "Payment problem", "assist", "Someone may need to check the payment provider",
       r"payment", r"charged", r"card (was )?(declined|rejected)", r"paid twice", r"pay (with|by)", r"płatnoś", r"zapłac", r"obciąż", r"blik", r"pobra(no|ło)",
       r"оплат", r"платёж", r"платеж", r"списал", r"карт(а|у|ой)"),
    _t("invoice_request", "VAT invoice", "automate", "Collect the details, issue in one step",
       r"invoice", r"vat", r"faktur", r"\bnip\b", r"счёт-фактур", r"счет-фактур", r"фактур", r"инвойс"),
    _t("discount_code", "Discount code", "automate", "Answer is fixed policy",
       r"discount", r"promo", r"coupon", r"voucher", r"welcome10", r"rabat", r"kod(u|em)? (rabat|promo)", r"kupon",
       r"скидк", r"промокод", r"купон"),
    _t("product_question", "Product care and use", "automate", "Answered from product pages",
       r"dishwasher", r"induction", r"microwave", r"oven", r"wash", r"material", r"dimensions", r"how (big|heavy)",
       r"zmywar", r"indukc", r"mikrofal", r"piekarnik", r"pra(ć|nie)", r"wymiar", r"materiał",
       r"посудомо", r"индукц", r"микроволн", r"духовк", r"стира", r"размер", r"материал"),
    _t("account_access", "Login and password", "automate", "Reset steps are fixed",
       r"password", r"log ?in", r"sign in", r"reset", r"hasł", r"zalogowa", r"logowan", r"konta", r"парол", r"войти", r"вход", r"логин"),
    _t("stock_availability", "Back in stock", "automate", "Answer is fixed policy",
       r"in stock", r"out of stock", r"restock", r"available again", r"back in", r"dostępn", r"na stanie", r"magazynie", r"znowu będzie",
       r"в наличии", r"наличи", r"появится", r"поступлени"),
    _t("warranty_claim", "Warranty claim", "assist", "Someone has to judge the defect",
       r"warranty", r"defect", r"after .{0,12}months", r"gwaranc", r"reklamac", r"wada", r"wady", r"po .{0,14}miesiąc", r"гаранти", r"дефект", r"рекламаци", r"брак\b", r"через .{0,14}месяц"),
    _t("privacy_request", "Personal data request", "human", "Legal deadline and identity check",
       r"gdpr", r"delete (all )?my (data|account|personal)", r"personal data", r"rodo", r"usuni(ę|e)ci", r"dan(e|ych) osobow", r"usun(ąć|ięcie) .{0,10}(konto|dane)",
       r"персональн", r"удалить .{0,20}(данные|аккаунт)", r"удалите .{0,20}(данные|аккаунт)"),
    _t("serious_complaint", "Legal, safety or chargeback", "human", "Money, health or legal risk",
       r"lawyer", r"legal action", r"court", r"chargeback", r"injur", r"burn(ed|t) (my|her|his)", r"hospital", r"consumer (rights|protection)", r"cut (my|her|his)", r"allerg",
       r"prawnik", r"adwokat", r"sąd", r"uokik", r"rzecznik", r"poparz", r"skalecz", r"szpital", r"chargeback",
       r"юрист", r"адвокат", r"\bсуд\b", r"в суд", r"порез", r"ожог", r"обжёг", r"обжег", r"больниц", r"чарджбэк"),
    _t("other", "Other", "human", "Not a recognised request type"),
]}

# Checked first, because missing one of these costs more than a wrong label elsewhere.
PRIORITY = ("serious_complaint", "privacy_request")

_COMPILED = {k: [re.compile(r"(?<!\w)" + p, re.I) for p in t.patterns] for k, t in TYPES.items()}


def classify(subject, body=""):
    """Return (type key, score). A subject match counts double."""
    scores = {}
    for key, patterns in _COMPILED.items():
        score = sum(2 * bool(p.search(subject)) + bool(p.search(body)) for p in patterns)
        if score:
            scores[key] = score
    for key in PRIORITY:
        if key in scores:
            return key, scores[key]
    if not scores:
        return "other", 0
    # Ties go to the type listed first, so results do not depend on dict order.
    return max(scores.items(), key=lambda kv: kv[1])


def detect_language(text):
    """EN, PL or RU. Good enough for these three; other languages fall through to 'en'."""
    letters = [c for c in text.lower() if c.isalpha()]
    if not letters:
        return "en"
    if sum("а" <= c <= "я" or c == "ё" for c in letters) / len(letters) > 0.3:
        return "ru"
    words = set(re.findall(r"\w+", text.lower()))
    polish = {"nie", "się", "jest", "czy", "dzień", "dobry", "proszę", "zamówienie", "mam", "na", "jak", "ale", "już", "za", "dla", "witam", "moje", "z", "w", "mi", "do"}
    english = {"the", "is", "my", "you", "and", "to", "i", "a", "it", "for", "of", "have", "can", "not", "your", "with"}
    accents = sum(c in "ąćęłńśźż" for c in letters)
    return "pl" if accents * 2 + len(words & polish) > len(words & english) else "en"
