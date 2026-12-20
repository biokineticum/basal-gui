from basal.client import Basal

b = Basal("http://127.0.0.1:8000")

state = "Klient: od wczoraj nie mogę zalogować się do bankowości internetowej, system pokazuje błąd hasła."

questions = {
    "dzial": {
        "type": "choice",
        "instructions": "Do którego działu skierować zgłoszenie?",
        "criteria": {
            "karty": "Reklamacje i problemy z kartami",
            "online": "Wsparcie bankowości elektronicznej",
            "kredyty": "Kredyty i pożyczki",
        },
    },
    "pilne": {
        "type": "noul",  # odpowiedź tak/nie
        "instructions": "Czy klient ma zablokowany dostęp do usługi?",
    },
}

res = b.decide(state, questions)
print(res)
