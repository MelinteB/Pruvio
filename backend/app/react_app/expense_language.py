"""Translate fixed report labels only. Never translate employee or supplier content."""
from datetime import date
from decimal import Decimal

RO = {
    'Select a supplier to open the attached receipt.':'Selectați furnizorul pentru a deschide bonul atașat.',
    'Select a supplier to open the private report and add a missing photo.':'Selectați furnizorul pentru a deschide decontul privat și a adăuga fotografia lipsă.',
    'Exchange rate date':'Data cursului valutar','Each expense date':'Data fiecărei cheltuieli',
    'Expense report':'Decont de cheltuieli', 'Expense':'Cheltuială', 'Powered by Pruvs':'Generat cu Pruvs',
    'Expense period':'Perioada cheltuielilor', 'Settlement by currency':'Decontare pe monede',
    'Unit':'Valută','Claim':'Total solicitat','VAT included':'TVA inclusă','Company paid':'Plătit de firmă',
    'Employee paid':'Plătit de angajat','Advance':'Avans','Balance':'Sold',
    'Return to company':'De restituit firmei', 'Reimburse employee':'De plătit angajatului',
    'No balance':'Sold zero', 'Indicative claim total':'Total orientativ',
    'Settlement':'Decontare', 'Use original currencies above. Reference rates are listed below.':
    'Se folosesc monedele originale din tabel. Cursurile de referință apar mai jos.',
    'Company and assignment':'Companie și deplasare','Company':'Companie','Employee':'Angajat',
    'Address':'Adresă','Registration':'Identificare','Tax ID':'CUI','VAT':'TVA','Reg.':'Nr. reg.',
    'Purpose':'Scop','From':'Plecare','To':'Sosire','Project':'Proiect',
    'Cost center':'Centru de cost','Approver':'Responsabil aprobare',
    'Flight outbound':'Zbor dus','Flight return':'Zbor retur','Taxi outbound':'Taxi la plecare',
    'Taxi return':'Taxi la întoarcere','Accommodation':'Cazare','Restaurant attendees':'Participanți la masă',
    'Other notes':'Alte observații','Ground transport':'Transport terestru','Public transport':'Transport public',
    'Restaurant':'Restaurant','Parking':'Parcare','Tolls':'Taxe de drum','Fuel':'Combustibil',
    'Client meeting':'Întâlnire cu clientul','Other':'Altele',
    'Itemized expenses':'Detalierea cheltuielilor','Ref':'Nr. document','Notes':'Observații',
    'Date / source':'Dată / sursă','Supplier and details':'Furnizor și detalii',
    'Category / payer':'Categorie / plătitor','Receipt':'Bon','Split share':'Cotă individuală',
    'Manual rate':'Curs manual','Reference rates':'Cursuri de referință',
    'Review and approval':'Verificare și aprobare',
    'Verify receipts, VAT, business purpose and applicable company policy before signing. Split claims cover only the selected share.':
    'Înainte de semnare, verificați documentele, TVA, justificarea și regulile companiei. La note împărțite se decontează doar cota selectată.',
    'Prepared by ____________________      Approved by ____________________      Date ______________':
    'Întocmit de ____________________      Aprobat de ____________________      Data ______________',
    'Summary only':'Rezumat','Source documents are excluded from this copy.':'Acest exemplar nu include documentele justificative.',
    'Source documents':'Documente justificative', 'Attachment':'Anexă','Original scan attached':'Document original atașat',
    'Source unavailable or held by another account.':'Document indisponibil sau deținut de alt cont.',
    'Original file unavailable; restore it from the receipt page.':'Fișier indisponibil. Restaurați-l din pagina bonului.',
}


class ReportLanguage:
    def __init__(self, lang):
        self.ro = lang == 'ro'

    def __call__(self, label):
        return RO.get(label, label) if self.ro else label

    def money(self, value):
        text = f'{Decimal(value):,.2f}'
        return text.translate(str.maketrans(',.', '.,')) if self.ro else text

    def day(self, value):
        if not self.ro or not value:
            return value
        try:
            return date.fromisoformat(value).strftime('%d.%m.%Y')
        except (ValueError,TypeError):
            return value

    def count(self, n):
        if self.ro:
            return f"{n} " + ('cheltuială' if n == 1 else ('de ' if n % 100 >= 20 or n % 100 == 0 else '') + 'cheltuieli')
        return f'{n} item' + ('s' if n != 1 else '')
