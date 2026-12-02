# EÜR: Deine Steuerzahlen aus ERPNext

Diese Anleitung zeigt, wie du aus deiner Buchhaltung in ERPNext die Zahlen für die Anlage EÜR, die
Umsatzsteuer-Voranmeldung, die Umsatzsteuer-Jahreserklärung und das Anlageverzeichnis (AVEÜR) holst und in
dein Steuerprogramm (zum Beispiel WISO) überträgst. Die Bezeichnungen entsprechen der deutschen Oberfläche von ERPNext v16.

**Wichtig:** Die App ist eine Rechenhilfe und keine Steuerberatung. Prüfe die Zahlen, bevor du etwas an das
Finanzamt schickst, und vergleiche die Kennzahlen mit dem Formular oder der Maske in deinem Steuerprogramm.

## Wo finde ich die Berichte?

Öffne den Arbeitsbereich **EÜR** (Apps-Bildschirm oder Suche). Dort gibt es Verknüpfungen zu:

- **EÜR**: die Anlage EÜR.
- **USt-Jahreserklärung**: die Zahlen für die Umsatzsteuer-Jahreserklärung.
- **USt-Voranmeldung**: die Zahlen für die monatliche oder vierteljährliche Umsatzsteuer-Voranmeldung.
- **Anlageverzeichnis (AVEÜR)**: die Anlage AVEÜR mit deinem persönlichen Anlagespiegel.
- **EÜR-Kontenzuordnung**: welches Konto in welche Zeile der EÜR gehört.
- **EÜR-Einstellungen**: Steuerkonten, steuerfreie Erlöse, Soll-Versteuerung.

Die Berichte sind für die Rollen Accounts User, Accounts Manager und Auditor sichtbar.

Oben im Bericht stellst du ein: **Firma**, **Geschäftsjahr** oder **Von/Bis-Datum**, und bei Bedarf einen
**Zeitraum** (Jahr, Quartal Q1 bis Q4 oder einen einzelnen Monat). Für die Steuererklärung wählst du das
ganze Jahr.

## Wie liest du die EÜR?

Die Tabelle hat vier Spalten: **Zeile** (Zeilennummer im Formular), **Bezeichnung**, **Position**
(Kennziffer) und **Betrag**.

- Fette Zeilen ohne Betrag sind Überschriften (zum Beispiel *Betriebseinnahmen*).
- Fette Zeilen mit Betrag sind Summen: Zeile 23 (Summe Betriebseinnahmen), 75 (Summe Betriebsausgaben),
  76, 77 und 97 (vorläufiger Gewinn oder Verlust). Zeile 77 wird negativ gezeigt, weil sie abgezogen wird.
- Mit dem Filter **Nur Zeilen mit Werten** (standardmäßig an) siehst du nur Zeilen, in denen etwas steht.
  Schalte ihn aus, wenn du das ganze Formular sehen willst.
- Ein Klick auf einen Betrag öffnet **EÜR Buchungen**: alle Buchungen hinter dieser Zeile mit Datum,
  Beleg, Rechnung, Konto und Betrag. So findest du, woher eine Zahl kommt.
- Oben stehen Kennzahlen: Betriebseinnahmen, Betriebsausgaben, Gewinn/Verlust und die Zahl der **Hinweise**.

### Nach Zahlungsdatum

Die EÜR zählt, wann das Geld fließt, nicht, wann die Rechnung geschrieben wurde:

- Eine Rechnung zählt erst, wenn sie bezahlt wird. Zahlst du in Raten, zählt jede Rate anteilig. Netto und
  Umsatzsteuer bzw. Vorsteuer werden im gleichen Verhältnis aufgeteilt. Ist die Rechnung ganz bezahlt,
  stimmt die Summe auf den Cent.
- Eine Zahlung für mehrere Rechnungen oder Gutschriften wird auf die Rechnungen verteilt.
- **Skonto** und Abzüge senken die passenden Zeilen am Tag der Buchung.
- **Abschreibungen (AfA)** zählen am Buchungsdatum der Abschreibung, nicht am Zahlungsdatum.
- Stornierte Belege und andere Firmen zählen nicht.
- Eine Rechnung aus dem Dezember, die im Januar bezahlt wird, gehört in das Jahr der Zahlung.

## Übertragen in WISO

1. Bericht **EÜR** für das ganze Jahr öffnen, **Nur Zeilen mit Werten** angeschaltet lassen.
2. In WISO die Anlage EÜR öffnen und die Beträge Zeile für Zeile übernehmen. Die Spalte **Zeile** und die
   **Kennziffer** helfen dir, die richtige Eingabestelle zu finden.
3. Die Summen (Zeile 23, 75, 97) trägst du nicht ein. WISO rechnet sie selbst. Vergleiche aber: Stimmt
   dein Gewinn in WISO mit Zeile 97?
4. Prüfe zuerst die **Hinweise** (siehe unten), bevor du die Zahlen überträgst. Ein offener Hinweis bedeutet, dass ein
   Betrag fehlen oder in der falschen Zeile stehen kann.

Die Kennziffern und Zeilen sind nach den Formularen der App eingebaut. Sollte WISO eine Zeile anders
nummerieren oder aufteilen, gilt die Maske in WISO.

## Hinweise (Warnungen)

Über der Tabelle stehen Hinweise zu allem, was die App nicht zuordnen konnte. Nichts verschwindet still. Gehe
die Hinweise der Reihe nach durch.

| Hinweis | Was er bedeutet | Was du tun kannst |
|---|---|---|
| *Konto ... ist keiner EÜR-Zeile zugeordnet* | Ein Erlös-, Aufwands- oder Steuerkonto hat Buchungen, aber keine Zeile. | In **EÜR-Kontenzuordnung** das Konto einer Zeile zuordnen. |
| *Bestandskonto, meist ohne Auswirkung* | Ein Bestandskonto (zum Beispiel ein Geldtransit-Konto) hat einen Saldo. | Meist nichts. Prüfe nur, wenn der Betrag groß ist. |
| *Zahlung ... ist keiner Rechnung zugeordnet und wird nicht berücksichtigt* | Eine Anzahlung oder eine Zahlung ohne Rechnung. *Eingang* ist Geld, das du bekommen hast, *Ausgang* Geld, das du bezahlt hast. | Die Zahlung der Rechnung zuordnen (Zahlungsabgleich). Dann zählt sie zum Zahlungsdatum. |
| *Zahlung ... auf Eröffnungsrechnung ... wird nicht berücksichtigt* | Eine Zahlung auf eine Rechnung, die über das Werkzeug für Eröffnungsrechnungen angelegt wurde. | Siehe den Abschnitt *Start im neuen System*. |
| *Buchungssatz ... ohne Zahlung wurde nicht berücksichtigt* | Ein Buchungssatz ohne Bank oder Kasse, der ein zugeordnetes Konto berührt. | Prüfen, ob die Buchung wirklich Geld bewegt hat. Wenn ja, über Bank buchen. |

Typischer Fall: Im Januar bezahlst du eine Rechnung vom Vorjahr, die du nicht in ERPNext erfasst hast. Die
Zahlung steht als *nicht zugeordnet*. Entweder erfasst du die Rechnung nachträglich oder du buchst die
Ausgabe direkt auf das passende Aufwandskonto.

## Ist oder Soll: die Umsatzsteuer

- **Ist-Versteuerung** (Standard, wenn das Finanzamt dir nichts anderes genehmigt hat): Die Umsatzsteuer auf deine
  Verkäufe zählt, wenn der Kunde zahlt.
- **Soll-Versteuerung**: Die Umsatzsteuer zählt zum Rechnungsdatum.

Trage deine Art in **EÜR-Einstellungen** unter **Soll-Versteuerung** ein (angehakt = Soll, nicht angehakt =
Ist). In den Berichten **USt-Jahreserklärung** und **USt-Voranmeldung** kannst du die **Grundlage** für einen Lauf ändern.

Die Vorsteuer (gezahlte Umsatzsteuer auf Einkäufe) wird in beiden Fällen zum Datum der Eingangsrechnung
genommen. Deshalb kann die Vorsteuer in der USt-Erklärung (Kz 320) von Zeile 57 der EÜR abweichen. Die EÜR
rechnet nach Zahlung. Beide Zahlen sind für ihren Zweck richtig.

## USt-Jahreserklärung

Der Bericht zeigt Kennzahl, Zeile im Formular, Bemessungsgrundlage und Steuer, zum Beispiel für Umsätze zu
19 % und 7 %, innergemeinschaftliche Erwerbe, § 13b, Vorsteuer und das Ergebnis.

- **Vorauszahlungssoll:** Trage hier ein, was für das Jahr an Vorauszahlungen **festgesetzt** war (zum
  Beispiel durch die monatlichen oder vierteljährlichen Voranmeldungen, einschließlich einer
  Sondervorauszahlung). Das Ergebnis (Kz 820) ist die Steuer abzüglich dieses Betrags.
  **Gibst du nur eine Jahreserklärung ab, ohne Voranmeldungen, lass es bei 0.**
- Zahlungen, die du an das Finanzamt überwiesen hast (Konto *USt-Vorauszahlung*, *USt-Abschlusszahlung*),
  stehen nur zur Information da und werden **nicht** abgezogen.
- Die Bemessungsgrundlagen zeigt der Bericht mit Cent. Im Formular trägst du volle Euro ein.
- Der Bericht nennt die Grundlage (Ist oder Soll) und erinnert dich, die Kennzahlen mit der WISO-Maske
  abzugleichen. Bitte tu das wirklich.
- Erlöse ohne Umsatzsteuer (zum Beispiel steuerfreie Lieferungen ins EU-Ausland oder Ausfuhren) ordnest du in
  **EÜR-Einstellungen** unter **Steuerfreie Erlöskonten** einer Art zu. Ohne Zuordnung erscheint ein Hinweis.

**Bekannte Lücken:** Kz 877/878 (weitere § 13b-Fälle) und Kz 157 (Umsätze zu 0 %) fehlen. Bei § 13b wird mit
19 % gerechnet. Rechnungen mit gemischten Steuersätzen oder teils steuerfreien Positionen werden nach einer
einfachen Regel aufgeteilt. Prüfe solche Fälle von Hand.

## USt-Voranmeldung

Der Bericht **USt-Voranmeldung** liefert die Zahlen für die Umsatzsteuer-Voranmeldung (monatlich oder
vierteljährlich), die du in ELSTER oder WISO einträgst. Er rechnet mit denselben Buchungen und Regeln wie
die USt-Jahreserklärung, zeigt aber nur einen Monat oder ein Quartal und die Kennzahlen des
Voranmeldungsformulars: Kz 41, 43, 48, 81, 86, 89, 93, 45, 46/47 bei den Umsätzen, dann die Umsatzsteuer
insgesamt, die Vorsteuer (Kz 66, 61, 62, 67), den verbleibenden Betrag, Kz 39 und das Ergebnis in Kz 83.

**So gehst du vor:**

1. Bericht öffnen. Er startet mit dem **Vormonat**, weil du meist den letzten Monat meldest. Für ein
   Quartal oder einen anderen Monat änderst du **Geschäftsjahr** und **Zeitraum** (Monat 01 bis 12 oder
   Quartal I bis IV).
2. Die **Hinweise** über der Tabelle prüfen, wie bei den anderen Berichten (nicht zugeordnete Erlöse ohne
   Umsatzsteuer, Steuerkonten ohne Art).
3. Die Werte Kennzahl für Kennzahl in ELSTER oder WISO übertragen. Ein Klick auf einen Steuerbetrag zeigt
   die Buchungen auf den zugehörigen Steuerkonten. Bei Ist-Versteuerung gibt es diesen Link für Kz 81 und
   86 nicht, weil dort die Umsatzsteuer nach Zahlung gezählt wird.

**Ist oder Soll:** Die Grundlage kommt aus den **EÜR-Einstellungen** (Soll-Versteuerung) und lässt sich im
Bericht über den Filter **Grundlage** für einen Lauf ändern. Bei Ist zählt die Umsatzsteuer auf deine
Verkäufe zum Zahlungsdatum. Eine Teilzahlung verteilt sich anteilig auf die Monate der Zahlungen. Vorsteuer,
innergemeinschaftlicher Erwerb, § 13b und Einfuhrumsatzsteuer zählen zum Buchungsdatum der Rechnung. Bei
Soll zählt alles zum Rechnungsdatum. Die Basis steht oben im Bericht und in der ersten Tabellenzeile.

**Sondervorauszahlung (Kz 39):** Die Sondervorauszahlung (1/11 der Vorjahres-Vorauszahlungen) gibt es nur
bei **Monatsmeldung mit Dauerfristverlängerung**. Du verrechnest sie mit der Dezember-Voranmeldung. Gib den
Betrag im Filter **Sondervorauszahlung (Kz 39)** ein, oder hinterlege ihn einmal in den
**EÜR-Einstellungen**: Häkchen **Dauerfristverlängerung** setzen und in der Tabelle **Sondervorauszahlungen**
das Jahr und den Betrag eintragen. Ist der Filter leer, übernimmt die Dezember-Voranmeldung den Betrag ihres
Jahres aus den Einstellungen. Ein im Filter eingetragener Wert hat Vorrang.

- Die App zieht ihn nur ab, wenn der Zeitraum der **Kalendermonat Dezember** ist. In allen anderen
  Zeiträumen, auch im IV. Quartal, steht Kz 39 auf 0. Der Filterwert wird dort ignoriert, und ein Hinweis
  erklärt das.
- Im Bericht steht Kz 39 mit **negativem Vorzeichen**, weil es abgezogen wird. In ELSTER trägst du den
  Betrag in Kz 39 als **positive Zahl** ein.
- Kz 83 ist der verbleibende Betrag (Umsatzsteuer minus Vorsteuer) abzüglich Kz 39. Ein negativer Wert ist
  ein Überschuss zu deinen Gunsten. ELSTER rundet Kz 83 selbst.
- Ein im Filter eingetragener Wert bleibt stehen, wenn du den Zeitraum wechselst. Lösche ihn nach der
  Dezember-Meldung wieder. Der Wert aus den Einstellungen gilt nur für das Jahr, in dem er eingetragen ist.

**Bemessungsgrundlagen und Cent:** Der Bericht zeigt alle Beträge mit Cent. ELSTER erwartet die
Bemessungsgrundlagen der Kz 41 bis 89 in **vollen Euro** und schneidet die Cent ab. Die Steuer zu Kz 81 und
86 berechnet ELSTER selbst aus der Bemessungsgrundlage. Deshalb weicht sie um wenige Cent von der Steuer im
Bericht ab. Das ist normal. Der Bericht weist darauf hin.

**Warnungen:**

- Wählst du einen Zeitraum, der kein Kalendermonat und kein Kalendervierteljahr ist (zum Beispiel das ganze
  Jahr oder 15.01. bis 14.02.), erscheint eine orange Warnung über der Tabelle. Kz 39 und Kz 83 bleiben dann
  leer, und die Karte Kz 83 zeigt „-“ statt einer Null. Wähle einen Monat oder ein Quartal.
- Bei Ist-Versteuerung zählen Zahlungen ohne zugeordnete Rechnung nicht in Kz 81 und 86. Sie stehen als
  Warnung über der Tabelle und in der Karte Hinweise.
- Bei Ist-Versteuerung führt ein Klick auf Kz 81 oder 86 zu den Buchungen (EÜR-Zeilen 15 und 17).
- Die Hinweise zu nicht zugeordneten Erlösen und Steuerkonten ohne Art sind dieselben wie in der
  USt-Jahreserklärung.

**Abgleich mit der Jahreserklärung:** Die zwölf Monate zusammen ergeben die Werte der USt-Jahreserklärung
für dasselbe Jahr (bis auf wenige Cent durch Rundung), ein Quartal ist die Summe seiner drei Monate. Kz 83
entspricht dabei dem Ergebnis der Jahreserklärung ohne ihr Vorauszahlungssoll (bei Sondervorauszahlung ist
die Summe um Kz 39 kleiner).

## Konten zuordnen

In **EÜR-Kontenzuordnung** steht pro Konto die Zeile der EÜR. Für den Kontenrahmen **SKR03** legt die App
die Zuordnung beim Installieren selbst an, und zwar nur einmal pro Firma. Deine Änderungen bleiben, die App
ändert oder löscht nichts.

- Ein Konto soll in eine andere Zeile: den Eintrag ändern.
- Ein Konto soll nicht in die EÜR: den Eintrag löschen oder einer anderen Zeile zuordnen. Hat das Konto
  Buchungen, erscheint dafür ein Hinweis.
- Ein neues Konto (zum Beispiel für eine neue Kostenart) legst du in der Kontenzuordnung selbst an.
- Fehlende Standard-Einträge holst du zurück (auch gelöschte Einträge kommen dann wieder). Das macht ein
  Administrator in der Konsole:

  ```bash
  bench --site <site> execute euer.defaults.ensure_default_mapping --kwargs "{'company': 'Meine Firma', 'force': True}"
  ```

- Für **SKR04** gibt es keine Standard-Zuordnung. Dort musst du alle Konten selbst zuordnen.

## AVEÜR: das Anlageverzeichnis

Der Bericht **Anlageverzeichnis (AVEÜR)** liest deine Anlagen (Anlagen in ERPNext) und ihre gebuchte
Abschreibung. Er hat zwei Teile: die Zeilen des Formulars (immaterielle Wirtschaftsgüter, Kfz,
Büroausstattung, andere bewegliche Wirtschaftsgüter, Sonderabschreibungen, Summe AfA Kz 490) und darunter
den **persönlichen Anlagespiegel** mit Buchwert am Anfang, Zugang, Abschreibung, Abgang und Buchwert am
Ende.

So arbeitest du damit:

1. In jeder **Anlagenkategorie** wählst du die **AVEÜR-Gruppe** (Kfz, Büroausstattung, Andere oder
   Immaterielle Wirtschaftsgüter). Ohne Auswahl zählt die Kategorie als *Andere*, und ein Hinweis nennt sie.
2. Bei einem Elektro- oder Hybridelektrofahrzeug setzt du am Anlagegut den Haken
   **Elektro-/Hybridelektrofahrzeug** (Kz 407).
3. Die Abschreibung muss als Buchungssatz gebucht sein (Abschreibungsbuchung der Anlage). Nur gebuchte
   Abschreibungen zählen, und zwar zum Buchungsdatum.
4. **Sonderabschreibungen** (Kz 480) brauchen ein Konto 4850 mit Kontotyp *Abschreibung*, das der Zeile 34
   zugeordnet ist. In der SKR03-Vorlage von ERPNext gibt es dieses Konto nicht, du legst es selbst an.
5. Die Summe der AfA (Kz 490) wird mit Zeile 33 der EÜR verglichen. Weichen sie ab, erscheint ein Hinweis:
   Prüfe dann, ob alle Abschreibungskonten der Zeile 33 zugeordnet sind.

Geringwertige Wirtschaftsgüter und der Sammelposten laufen nur über die Kontenzuordnung (Konten 4855 und
4860), nicht über den AVEÜR-Bericht.

## Start im neuen System (Go-live)

Wenn du zum Jahresanfang auf ERPNext umsteigst, gibt es offene Posten aus dem Vorjahr: Rechnungen, die noch
nicht bezahlt sind.

- **Erfasse offene Rechnungen als ganz normale Rechnungen** (Ausgangs- und Eingangsrechnung mit Datum im
  alten Jahr und mit den richtigen Erlös- oder Aufwandskonten), **nicht** über das Werkzeug für
  Eröffnungsrechnungen.
- Warum: Eröffnungsrechnungen liegen auf einem Übergangskonto. Eine Zahlung darauf kann die EÜR nicht
  zuordnen und zeigt nur den Hinweis *Zahlung auf Eröffnungsrechnung*. Bei einer normalen Rechnung zählt die
  Zahlung im neuen Jahr richtig, weil ja erst dann das Geld fließt.

## Kurz-Check vor der Abgabe

1. Alle Hinweise in EÜR geprüft oder verstanden.
2. EÜR-Zahlen in WISO übertragen, Gewinn mit Zeile 97 verglichen.
3. USt-Voranmeldung: Zeitraum (Monat oder Quartal), Grundlage (Ist/Soll) und bei Monatsmeldung im
   Dezember die Sondervorauszahlung geprüft, Kennzahlen mit ELSTER/WISO verglichen.
4. USt-Jahreserklärung: Grundlage (Ist/Soll) und Vorauszahlungssoll geprüft, Kennzahlen mit WISO verglichen.
5. AVEÜR: Gruppen der Anlagenkategorien gesetzt, Summe AfA stimmt mit EÜR Zeile 33.
6. Bei Unsicherheit: Steuerberater fragen.
