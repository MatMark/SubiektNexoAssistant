import { Box, Warehouse, ChartNoAxesCombined, BookOpen, Users, ClipboardList } from '@lucide/vue'

export const prompts = [
  {
    icon: Box,
    topic: 'Asortyment',
    color: 'blue',
    caption: 'Znajdź produkt po nazwie',
    question: 'Jaki symbol ma produkt o nazwie „Balsam do ciała nawilżający 200 ml”?'
  },
  {
    icon: Warehouse,
    topic: 'Magazyn',
    color: 'teal',
    caption: 'Sprawdź niskie stany magazynowe',
    question:
      'Które produkty w magazynie MAG mają dostępne mniej niż 50 sztuk? Podaj symbole i ilości.'
  },
  {
    icon: ChartNoAxesCombined,
    topic: 'Sprzedaż',
    color: 'violet',
    caption: 'Podsumuj obroty za miesiąc',
    question: 'Jakie były obroty netto i brutto za marzec 2026? Podaj też liczbę dokumentów.'
  },
  {
    icon: BookOpen,
    topic: 'Dokumentacja',
    color: 'amber',
    caption: 'Sprawdź format symbolu waluty',
    question: 'Jaką długość ma symbol waluty według dokumentacji nexo?',
    docs: true
  },
  {
    icon: Users,
    topic: 'Kontrahenci',
    color: 'blue',
    caption: 'Wyszukaj kontrahenta',
    question: 'Wyszukaj kontrahentów ze słowem „Market” w nazwie.'
  },
  {
    icon: ClipboardList,
    topic: 'Zamówienia',
    color: 'teal',
    caption: 'Sprawdź status zamówień',
    question: 'Pokaż ostatnie zamówienia od klientów i ich statusy.'
  },
  {
    icon: Warehouse,
    topic: 'Magazyn',
    color: 'teal',
    caption: 'Poznaj jednostki magazynowe',
    question: 'W jakiej jednostce nexo podaje ilość dostępną w stanach magazynowych?',
    docs: true
  },
  {
    icon: ChartNoAxesCombined,
    topic: 'Sprzedaż',
    color: 'violet',
    caption: 'Sprawdź zasady cenników',
    question: 'Ile cenników bazowych może mieć jeden poziom cen?',
    docs: true
  },
  {
    icon: Box,
    topic: 'Asortyment',
    color: 'blue',
    caption: 'Sprawdź limit znaków w nazwie',
    question: 'Jak długa może być nazwa asortymentu według opisu SDK?',
    docs: true
  }
]
