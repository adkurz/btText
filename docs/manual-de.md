# btText – Benutzerhandbuch

btText ist eine Windows-Anwendung zum Verwalten und schnellen Einfügen von häufig verwendeten Texten. Diese Texte werden in einer SQLite-Datenbank als **Textbausteine** gespeichert. Kategorien, die Suche, Tastenkürzel und optionale Hotstrings helfen dabei, den passenden Text schnell zu finden.

Die Anleitung richtet sich an Endnutzer der kompilierten Windows-Version. Für die Ausführung aus dem Quellcode gelten andere Voraussetzungen; sie wird hier nicht beschrieben.

## Inhalt

[TOC]

## Voraussetzungen

- Windows 11 (X64)
- eine btText-Installationsdatei oder das portable ZIP-Archiv

Die vorgefertigten Pakete enthalten die benötigte Laufzeit. Python muss nicht installiert werden.

## Installation

### Installierbare Version

Wählen Sie einen leeren Ordner oder eine bestehende installierte btText-Version.
Portable btText-Ordner können nicht als Installationsziel verwendet werden.
Installieren Sie in einen separaten Ordner und öffnen Sie die portable
Datenbank anschließend in der installierten Anwendung. Zusätzliche Dateien
im Programmordner bleiben bei Updates und bei der Deinstallation erhalten.

1. Starten Sie `btText-<Version>-setup-windows.exe`.
2. Wählen Sie aus, ob Sie eine Desktopverknüpfung erstellen und btText bei der Windows-Anmeldung automatisch starten möchten.
3. Schließen Sie die Installation ab und starten Sie btText über das Startmenü oder die ggf. erstellte Desktopverknüpfung.

Für ein Update starten Sie das neue Installationsprogramm, ohne btText vorher zu deinstallieren. Es übernimmt den bisherigen Installationsordner und Ihre Auswahl für Desktopverknüpfung und Autostart. Falls btText noch läuft, fordert das Installationsprogramm es zum Beenden auf.

Die Installation gilt nur für den aktuellen Windows-Benutzer und benötigt keine Administratorrechte. Die Programmdateien liegen normalerweise unter:

```text
%LOCALAPPDATA%\Programs\btText
```

Einstellungen und die Standarddatenbank werden getrennt von den Programmdateien gespeichert:

```text
%APPDATA%\btText\settings.ini
%APPDATA%\btText\data.db
```

### Portable Version

1. Entpacken Sie `btText-<Version>-portable-windows.zip` in einen eigenen, beschreibbaren Ordner.
2. Starten Sie `btText.exe` aus dem entpackten btText-Ordner.

Die portable Version speichert `settings.ini` und die Standarddatenbank `data.db` imselben Ordner, in welchem sich die Datei  `btText.exe` befindet. Verschieben oder sichern Sie immer den gesamten Ordner, wenn Sie die portable Version auf einen anderen Datenträger übertragen.

Verwenden Sie keinen geschützten Ordner wie `C:\Program Files`, weil btText anderenfalls nicht in der Lage ist, Einstellungen zu speichern und somit nicht korrekt funktionieren kann.

### Erster Start und Datenbank

Beim ersten Start fragt btText, ob eine neue Datenbank erstellt oder eine vorhandene Datenbank geöffnet werden soll.

- **Neue Datenbank erstellen** öffnet einen Speicherdialog. Werden in diesem Dialog keine Änderungen vorgenommen, wird eine Datenbank mit dem Namen `data.db` im Standardverzeichnis gespeichert. Installierte Version: `%APPDATA%\btText\`. Portable Version: Neben der Datei `btText.exe`.
- **Vorhandene Datenbank öffnen** öffnet eine bereits vorhandene btText-Datenbank.
- **Abbrechen** beendet die Auswahl. Ohne Datenbank kann btText nicht arbeiten.

Die gewählte Datenbank wird für die folgenden Starts gespeichert. Eine Datei im aktiven Datenordner wird als relativer Name gespeichert; Datenbanken in anderen Ordnern bleiben als absoluter Pfad erhalten.

Nach der Datenbankauswahl läuft btText im Hintergrund weiter. Das Hauptfenster wird beim Start nicht automatisch angezeigt. Stattdessen finden Sie btText über sein Symbol im Windows-Infobereich. So bleibt das Programm jederzeit verfügbar, ohne dauerhaft Platz auf dem Bildschirm oder in der Taskleiste zu beanspruchen.

### Portable und installierte Version wechseln

btText verschiebt oder löscht portable Daten nicht automatisch. Um eine portable Datenbank mit der installierten Version weiterzuverwenden, gibt es zwei Wege:

- Starten Sie die installierte Version, wählen Sie **Datenbank wechseln** und öffnen Sie die portable `data.db`. Die Datei bleibt an ihrem bisherigen Ort.
- Kopieren Sie die portable `data.db` vor dem ersten Start der installierten Version nach `%APPDATA%\btText\data.db`.

Erstellen Sie vor dem Kopieren oder Verschieben eine Sicherung. Überschreiben Sie keine Datenbank, deren Inhalt noch benötigt wird.

## Grundlegende Verwendung

btText ist als ständig verfügbares Hintergrundprogramm gedacht. Nach dem Start läuft es im Windows-Infobereich und wartet darauf, dass Sie einen Textbaustein benötigen. Das Hauptfenster öffnen Sie entweder mit der globalen Tastenkombination oder durch Anklicken des btText-Symbols im Infobereich.

So fügen Sie einen Textbaustein in ein anderes Programm ein:

1. Setzen Sie die Schreibmarke im Zielprogramm an die Stelle, an der der Text erscheinen soll.
2. Drücken Sie die globale btText-Tastenkombination – standardmäßig `Strg`+`Umschalt`+`Alt`+`T` – oder klicken Sie auf das btText-Symbol im Infobereich.
3. Wählen Sie im Hauptfenster die gewünschte Kategorie und anschließend den Textbaustein aus.
4. Drücken Sie `Eingabe` oder wählen Sie im Kontextmenü **Textbaustein einfügen**.

btText blendet daraufhin sein Hauptfenster aus, kehrt zum zuvor aktiven Programm zurück und fügt den Text an der dortigen Schreibmarke ein. Anschließend läuft btText weiterhin im Hintergrund und steht sofort für den nächsten Textbaustein zur Verfügung.

## Hauptfenster

Das Hauptfenster besteht aus zwei Bereichen:

- **Kategorien**: In dieser Baumansicht können Sie Kategorieen oder Unterkategorien auswählen.
- **Textbausteine**: In dieser Liste werden die Textbausteine der jeweils ausgewählten Kategorie angezeigt.

Die Liste zeigt unter anderem Name, Gewichtung und eine Inhaltsvorschau. Eine höhere Gewichtung ordnet einen Textbaustein in Such- und Listenansichten weiter oben ein. Dies dient lediglich zur Beeinflussung der Sortierreihenfolge, nicht zur  Bewertung des Textes selbst.

Die Statusleiste weist auf die wichtigsten Standardaktionen hin oder gibt Rückmeldungen bei bestimmten Schritten, etwa dem Kopieren eines Textbausteins oder einer Kategorie.

### Kategorien verwalten

Kategorien können verschachtelt werden. Öffnen Sie das Kontextmenü im Bereich **Kategorien** und verwenden Sie:

- **Neue Hauptkategorie** für eine Kategorie auf oberster Ebene;
- **Neue Unterkategorie** für eine Unterkategorie der Auswahl;
- **Umbenennen** oder `F2`, um die Auswahl umzubenennen;
- **Löschen** oder `Entf`, um die Kategorie einschließlich ihrer Unterkategorien und Textbausteine zu löschen.

Das Löschen einer Kategorie ist eine irreversible  Datenänderung. Alle in der Kategorie gespeicherten Textbausteine werden entgültig gelöscht, dies gilt ebenfalls für eventuell vorhandene Unterkategorien. Prüfen Sie daher immer sorgfältig den Bestätigungsdialog.

### Textbausteine anlegen und bearbeiten

Wählen Sie im Kategorienbaum eine Kategorie und öffnen Sie im Kontextmenü der Textbausteinliste **Neuer Textbaustein**. Füllen Sie anschließend die Felder aus:

- **Name**: Bezeichnung des Textbausteins; innerhalb einer Kategorie muss sie eindeutig sein.
- **Kategorie**: Zielkategorie des Textbausteins. Hier ist bereits die aktuell gewählte Kategorie vorbelegt.
- **Markdown-Formatierung aktivieren**: Aktiviert einfache Formatierungen für diesen Textbaustein. Schreibweisen, unterstützte Inhalte und das Verhalten verschiedener Zielprogramme beschreibt das Kapitel [Markdown-Formatierung](#markdown-formatierung).
- **Gewichtung**: Priorität für die Sortierung und Suche ("niedrig", "mittel", "hoch". Standard: "niedrig").
- **Hotstring**: optionales Kürzel für die automatische Erweiterung.
- **Inhalt**: der Text, der eingefügt werden soll.

Mit **Speichern** übernehmen Sie die Änderungen. Der Name und der Inhalt dürfen nicht leer sein. Ein [Hotstring](#hotstrings-einrichten) muss in der gesamten Datenbank eindeutig sein.

Zum Bearbeiten markieren Sie einen einzelnen Textbaustein und wählen im Kontextmenü **Textbaustein bearbeiten** oder drücken `F2`.

### Variablen

Textbausteine können Variablen enthalten, die btText unmittelbar vor dem Einfügen ersetzt. Variablennamen und Formatnamen sind unabhängig von der Sprache der Benutzeroberfläche immer Englisch. Beispielsweise fügt `{{date}}` das aktuelle Datum und `{{time}}` die aktuelle Uhrzeit ein.

Für Datum, Uhrzeit und deren Kombination stehen folgende Variablen zur Verfügung:

- `{{date}}`, `{{time}}` und `{{datetime}}` verwenden das kurze Format;
- `{{date:short}}`, `{{date:medium}}`, `{{date:long}}` und `{{date:full}}` wählen unterschiedlich ausführliche, sprachabhängige Datumsformate;
- dieselben Formatnamen können mit `time` und `datetime` verwendet werden;
- `{{date:iso}}`, `{{time:iso}}` und `{{datetime:iso}}` erzeugen ein festes, sprachunabhängiges ISO-Format.

Die sprachabhängigen Formate richten sich nach der aktuell von btText verwendeten Sprache. So kann `{{date:long}}` auf Deutsch beispielsweise `6. August 2026` und auf Englisch `August 6, 2026` ergeben. Alle Datums- und Zeitvariablen eines Einfügevorgangs verwenden denselben Zeitpunkt.

Zusätzlich stehen zwei Kontextvariablen zur Verfügung:

- `{{clipboard}}` fügt den aktuellen Unicode-Text aus der Windows-Zwischenablage ein. Enthält die Zwischenablage keinen Text, wird die Variable durch eine leere Zeichenfolge ersetzt. Die Variable liest den Inhalt erst für die Vorschau oder unmittelbar vor dem Einfügen und verändert ihn dabei nicht.
- `{{app}}` fügt den Dateinamen der ausführbaren Datei der Zielanwendung ein, beispielsweise `notepad.exe`. Fenstertitel und vollständige Programmpfade werden nicht ausgegeben. Als Ziel gilt das Fenster, das vor dem Öffnen von btText aktiv war.

Kontextvariablen unterstützen keine Formatangabe. Beim Speichern prüft btText lediglich ihre Schreibweise und greift dabei weder auf die Zwischenablage noch auf die Zielanwendung zu. Eine Vorschau benötigt dagegen den jeweiligen Kontext und kann deshalb einen Fehler melden. Eingefügte Kontextwerte werden nicht erneut als Variablen ausgewertet.

Mit `{{input:Beschriftung}}` können Sie einen Wert interaktiv abfragen. Beispielsweise zeigt `{{input:Kundennummer}}` vor der Vorschau oder dem Einfügen ein Eingabefeld mit der Beschriftung „Kundennummer“ an und setzt den eingegebenen Text an dieser Stelle ein. Benötigt ein Textbaustein mehrere unterschiedliche Eingaben, zeigt btText alle Felder gemeinsam in einem Dialog und in der Reihenfolge ihres ersten Vorkommens an. Eine Beschriftung ist erforderlich und darf keinen Doppelpunkt und keine Variablenklammern enthalten. Kommt dieselbe Beschriftung mehrfach vor, erscheint sie im Dialog nur einmal und btText verwendet die Antwort an allen Stellen. Eine leere Antwort ist zulässig. Wenn Sie den gemeinsamen Eingabedialog abbrechen, wird auch die Vorschau beziehungsweise das Einfügen ohne Fehlermeldung abgebrochen. Eingaben werden nicht erneut als Variablen ausgewertet.

`{{cursor}}` legt bei Textbausteinen ohne Markdown-Formatierung fest, wo sich die Schreibmarke nach dem Einfügen befinden soll. Die Anweisung selbst wird aus dem ausgegebenen Text entfernt. Steht nach ihr noch Text, bewegt btText die Schreibmarke nach dem Einfügen um die entsprechende Anzahl Zeichen zurück. `{{cursor}}` darf in einem Textbaustein nur einmal vorkommen und unterstützt keine Argumente. In der Vorschau wird nur der bereinigte Text angezeigt; eine Schreibmarkenbewegung findet dort nicht statt. Bei Hotstrings berücksichtigt btText zusätzlich ein beibehaltenes Begrenzungszeichen.

Um die Zeichen `{{` oder `}}` unverändert auszugeben, verdoppeln Sie die jeweilige Zeichenfolge zu `{{{{` beziehungsweise `}}}}`. Unbekannte Variablen, ungültige Formate und fehlerhafte Klammern verhindern das Einfügen und werden als Fehler gemeldet.

Im Textbaustein-Editor zeigt **Variable einfügen** die verfügbaren Variablen und deren mögliche Formate oder Einstellungen. Für `input` geben Sie anstelle eines Formats die gewünschte Beschriftung des zu erzeugenden Eingabefeldes ein. Für Variablen ohne zusätzliche Auswahl, etwa `{{app}}`, wird der Einstellungsbereich ausgeblendet. Im Eingabefeld Vorschau wird eine Vorschau der Variable angezeigt. Bei Variablen, bei welchen dies nicht möglich ist, wird dieser Bereich ebenfalls ausgeblendet. Der gewählte Ausdruck ersetzt die aktuelle Markierung oder wird an der Schreibmarke eingefügt. Mit **Vorschau** können Sie den vollständig aufgelösten Text in einem schreibgeschützten, mit der Tabulatortaste erreichbaren Textfeld prüfen und bei Bedarf kopieren. Beim Speichern prüft btText die Variablen erneut, speichert jedoch weiterhin den ursprünglichen Ausdruck und nicht den momentan angezeigten Wert.

### Markdown-Formatierung

Markdown ermöglicht einfache Formatierungen direkt im Inhalt eines Textbausteins. Aktivieren Sie dazu beim Anlegen oder Bearbeiten des Textbausteins **Markdown-Formatierung aktivieren**. Die Einstellung gilt nur für diesen Textbaustein; Textbausteine ohne aktiviertes Markdown werden weiterhin unverändert eingefügt.

Sie können unter anderem folgende Schreibweisen verwenden:

- `**wichtiger Text**` für **fetten Text**;
- `*betonter Text*` für *kursiven Text*;
- `# Überschrift` für eine Überschrift;
- `- Eintrag` für eine Aufzählung;
- `1. Eintrag` für eine nummerierte Liste;
- `[Bezeichnung](https://example.com)` für einen Link;
- `` `Code` `` für Code innerhalb einer Zeile;
- `>` am Zeilenanfang für ein Zitat.

Anklickbare Links müssen mit `http://`, `https://` oder `mailto:` beginnen. Andere Linkziele gibt btText aus Sicherheitsgründen als normalen beschrifteten Text ohne Linkfunktion aus.

Eine Leerzeile im Markdown-Text trennt zwei Absätze. Zeilen, die nur im Editor untereinander stehen, werden innerhalb eines normalen Absatzes dagegen wie fortlaufender Text behandelt. Für einen ausdrücklichen Zeilenumbruch innerhalb eines Absatzes können Sie am Ende der Zeile zwei Leerzeichen eingeben.

Beim normalen Kopieren, Einfügen oder Verwenden als Hotstring bereitet btText den Inhalt in mehreren Darstellungen vor. Das Zielprogramm entscheidet selbst, welche Darstellung es verwendet:

- Programme mit Textformatierung, beispielsweise Microsoft Word oder viele E-Mail-Programme, erhalten nach Möglichkeit Überschriften, Hervorhebungen, Listen und Links.
- Reintextprogramme wie Editor erhalten nur den lesbaren Text ohne Formatierungen. Zwischen zwei Absätzen bleibt dabei eine Leerzeile erhalten, damit die Absatzgliederung erkennbar bleibt.
- **Rohinhalt in die Zwischenablage kopieren** kopiert immer die ursprüngliche Markdown-Schreibweise und wendet keine Formatierung an.

Das Ergebnis kann sich je nach Zielprogramm leicht unterscheiden. Insbesondere kann Microsoft Word beim ausdrücklich als HTML eingefügten Text nach einem abschließenden Absatz eine zusätzliche Absatzmarke anzeigen. Beim von Word bevorzugten Rich-Text-Format vermeidet btText diese zusätzliche Absatzmarke. Bilder werden nicht eingebettet. Verwendet ein Markdown-Text eine Bildschreibweise, gibt btText stattdessen in allen Formaten den Alternativtext des Bildes aus.

Enthält ein Markdown-Textbaustein Variablen, ersetzt btText diese zuerst und formatiert anschließend den entstandenen Text. Direkt eingegebenes HTML wird aus Sicherheitsgründen nicht als Formatierung ausgeführt, sondern als normaler Text behandelt.

Die Variable `{{cursor}}` steht in Markdown-Textbausteinen nicht zur Verfügung, weil formatierte Zielprogramme die genaue Schreibmarkenposition nicht zuverlässig übermitteln. Wenn Sie `{{cursor}}` verwenden möchten, deaktivieren Sie die Markdown-Formatierung für diesen Textbaustein. btText weist beim Speichern auf eine unzulässige Kombination hin.

### Text einfügen oder kopieren

Öffnen Sie btText mit der globalen Tastenkombination oder über das Symbol im Infobereich und markieren Sie einen Textbaustein. Anschließend können Sie:

- `Eingabe` drücken oder im Kontextmenü **Textbaustein einfügen** wählen, um ihn in das zuvor aktive Windows-Fenster einzufügen;
- wählen Sie **Text in die Zwischenablage kopieren** oder drücken Sie `Strg`+`Umschalt`+`C`, um Variablen aufzulösen und den resultierenden Text zu kopieren. Interaktive Variablen werden dabei im selben gemeinsamen Dialog wie beim Einfügen eines Textbausteins abgefragt;
- wählen Sie **Rohinhalt in die Zwischenablage kopieren**, um den unveränderten Textbaustein einschließlich seiner Variablen-Platzhalter zu kopieren.

Für Textbausteine mit aktivierter Markdown-Formatierung gelten die im Kapitel [Markdown-Formatierung](#markdown-formatierung) beschriebenen Regeln. Der Befehl **Rohinhalt in die Zwischenablage kopieren** behält unabhängig davon stets den ursprünglichen Inhalt bei.

Beim Einfügen merkt sich btText das zuvor aktive Fenster, blendet sein eigenes Fenster aus und verwendet die Windows-Zwischenablage. Nach dem Vorgang wird der vorherige Inhalt der Zwischenablage wiederhergestellt, soweit dies möglich ist. btText wird dabei nicht beendet, sondern läuft im Hintergrund weiter und bleibt über Tastenkombination und Infobereich verfügbar. Das Zielprogramm muss ein normales Texteingabefeld bereitstellen. Ist kein gültiges vorheriges Fenster vorhanden oder kann es nicht aktiviert werden, zeigt btText einen Fehler an.

### Suchen

Drücken Sie `F3` oder wählen Sie **Bearbeiten > Suchen**. Geben Sie einen Suchbegriff ein, um Textbausteine anhand ihres Namens, Inhalts oder Hotstrings zu finden. Die Ergebnisse zeigen Name, Kategorie, Gewichtung und eine Inhaltsvorschau.

Wählen Sie ein Ergebnis und **Textbaustein anzeigen**, um btText zur passenden Kategorie zu navigieren und den Textbaustein zu markieren.

### Kopieren, Ausschneiden und Einfügen

Kategorien und Textbausteine können intern kopiert oder verschoben werden:

1. Markieren Sie eine oder mehrere Kategorien bzw. Textbausteine.
2. Wählen Sie **Kopieren** (`Strg`+`C`) oder **Ausschneiden** (`Strg`+`X`).
3. Wählen Sie das Ziel.
4. Wählen Sie **Hier einfügen** bzw. **In Kategorie einfügen** (`Strg`+`V`).

Mit `Strg`+`Umschalt`+`V` können Sie eine Kategorie auf oberster Ebene einfügen. Ein Textbaustein muss immer in einer Kategorie eingefügt werden. Beim Kopieren bleibt das Original erhalten; beim Ausschneiden wird es nach erfolgreichem Einfügen verschoben.

In der Textbausteinliste können Sie mit `Strg`+`A` alle sichtbaren Einträge auswählen. Mehrfachauswahl ist für Kopieren, Ausschneiden und Löschen möglich.

## Menüs und Tastenkürzel

Die Tastenkürzel werden in der deutschen Oberfläche als `Strg`, `Umschalt`, `Alt` und `Win` angezeigt. Die Bezeichnungen können je nach gewählter Oberflächensprache abweichen.

### Menü „Datei“

- **Datenbank wechseln**: Für den nächsten Start eine andere vorhandene Datenbank öffnen oder eine neue Datenbank anlegen.
- **Datenbankspeicherort anzeigen**: Den vollständigen Pfad der aktuell verwendeten Datenbank anzeigen, kopieren oder ihren Ordner öffnen.
- **Schließen**: Das Hauptfenster ausblenden. btText bleibt im Infobereich aktiv.
- **Beenden**: btText vollständig schließen.

### Menü „Bearbeiten“

- **Suchen** (`F3`): Textbausteine durchsuchen.
- **Einstellungen** (`Strg`+`,`): Sprache, Darstellung, Zwischenablage, Hotstrings und globale Tastenkombination konfigurieren.

### Menü „Hilfe“

- **Benutzerhandbuch anzeigen** (`F1`): Dieses Benutzerhandbuch im Standardbrowser öffnen.
- **Protokollordner öffnen**: Den Ordner mit einem Diagnoseprotokoll öffnen. Portable Versionen speichern es neben dem Programm unter `logs`, installierte Versionen unter `%APPDATA%\btText\logs`. Inhalte von Textbausteinen, Hotstrings und der Zwischenablage werden nicht protokolliert.
- **Über btText**: Version, Autor und Lizenz anzeigen.

### Kontextmenüs

Mit der rechten Maustaste oder dem Kontextmenübefehl der Tastatur öffnen Sie kontextabhängige Befehle für Kategorien und Textbausteine. Diese Menüs enthalten unter anderem neue Einträge, Einfügen, Kopieren, Ausschneiden, Umbenennen, Bearbeiten und Löschen.

## Hotstrings

Ein Hotstring ist ein Kürzel, das automatisch durch den Inhalt eines Textbausteins ersetzt wird. Beispiel:

```text
Hotstring: ;addr
Inhalt:   Musterstraße 12, 12345 Musterstadt
```

Wenn Sie in einem anderen Windows-Programm `;addr` und anschließend ein Leerzeichen, `Eingabe` oder ein Satzzeichen tippen, ersetzt btText das Kürzel durch den gespeicherten Inhalt. `Tab` und `Umschalt`+`Tab` lösen keine Erweiterung aus und bleiben für den Wechsel zwischen Eingabefeldern verfügbar.

Wenn Sie vor der Erweiterung schon weitertippen, bleiben das Kürzel, das Leerzeichen oder Satzzeichen und der nachfolgende Text stehen. Auch wenn Sie eine Variablenabfrage abbrechen, bleibt ein getipptes Leerzeichen oder Satzzeichen erhalten.

### Hotstrings einrichten

1. Öffnen Sie den Textbaustein mit `F2` oder legen Sie einen neuen an.
2. Tragen Sie im Feld **Hotstring** ein Kürzel ohne Leerzeichen ein.
3. Speichern Sie den Textbaustein.

btText lädt Hotstrings nach Änderungen automatisch neu. Achten Sie bei der Eingabe auf die gespeicherte Groß- und Kleinschreibung.

Sie können Begrenzungszeichen auch innerhalb eines Hotstrings verwenden, etwa in `adr.privat`. Ist allerdings bereits `adr` vergeben, würde der Punkt dieses kürzere Kürzel auslösen. In diesem Fall lehnt btText die Kombination beim Speichern ab, unabhängig davon, welches Kürzel Sie zuerst angelegt haben. `adr` und `adresse` lassen sich zusammen verwenden, weil der Buchstabe `e` keine Erweiterung auslöst.

Wenn btText beim Start auf einen bestehenden Konflikt hinweist, bleiben beide Textbausteine erhalten. Suchen Sie eines der Kürzel mit `F3` und ändern Sie es mit `F2`.

btText überwacht die Tastatur nur, wenn Hotstrings in den Einstellungen aktiviert sind, was standardmäßig der Fall ist. Die Eingabe wird beim Wechsel in ein anderes Vordergrundfenster neu begonnen. Mit der Rücktaste kann ein Teil des bisher eingegebenen Kürzels korrigiert werden.

## Einstellungen

Mit dem Schalter **OK** speichern Sie die Änderungen auf allen Registerkarten. Mit **Abbrechen** verwerfen Sie die Änderungen. Wenn das Speichern fehlschlägt, bleibt das Fenster geöffnet und Ihre Eingaben bleiben erhalten.

### Allgemein

- **Sprache**: Ändert die Sprache der Benutzeroberfläche. Die Änderung wird erst nach einem Neustart des Programms wirksam.
- **Kopierten Textbaustein im Windows-Zwischenablageverlauf speichern**: Ist diese Einstellung aktiviert, wird ein über btText kopierter Textbaustein im Windows-Zwischenablageverlauf gespeichert. Dies betrifft beide Kopierbefehle im Kontextmenü sowie die Tastenkombination `Strg`+`Umschalt`+`C`.
- **Kopierte Textbausteine in der Windows-Cloud speichern**: Erlaubt die Synchronisierung kopierter Textbausteine über die Windows-Cloud-Zwischenablage. Dies betrifft beide Kopierbefehle im Kontextmenü sowie die Tastenkombination `Strg`+`Umschalt`+`C`.

### Design

- **Darstellung**: Legt das Farbschema von btText fest. Sie können die **Systemeinstellung**, **Hell** oder **Dunkel** auswählen. Die Änderung wird nach einem Neustart des Programms wirksam.

### Hotstrings

- **Hotstrings aktivieren**: Schaltet die automatische Überwachung ein oder aus.
- **Endezeichen nach der Erweiterung erhalten**: Nach dem Einfügen des Textbausteins sendet btText das auslösende Leerzeichen, Satzzeichen oder die Taste `Eingabe` als Tastendruck. In einem Chat kann `Eingabe` die Nachricht sofort abschicken. Deaktivieren Sie die Option, wenn das Endezeichen bei erfolgreicher Erweiterung entfallen soll.
- **Nach der Erweiterung eine Windows-Benachrichtigung anzeigen**: Zeigt nach erfolgreicher Erweiterung eine Benachrichtigung im Windows-Infobereich an.
- **Nach der Erweiterung einen Sound abspielen**: Spielt nach einer erfolgreichen Erweiterung eine akustische Bestätigung ab. Diese Einstellung ist standardmäßig deaktiviert.

### Tastatur

Die globale Tastenkombination blendet das btText-Hauptfenster ein oder aus. Standardmäßig ist dies:

```text
Strg+Umschalt+Alt+T
```

Eine globale Tastenkombination muss mindestens eine Modifikatortaste (`Strg`, `Umschalt`, `Alt` oder die Windows-Taste) und genau eine weitere Taste enthalten. Wählen Sie **Neue Tastenkombination aufzeichnen**, drücken Sie die gewünschte Kombination und bestätigen Sie mit **OK**. `Esc` bricht die Aufzeichnung ab. Ist die Kombination bereits von einem anderen Programm belegt, behält btText die bisherige Kombination bei.

btText berücksichtigt Änderungen des aktiven Windows-Tastaturlayouts und registriert die globale Tastenkombination bei Bedarf neu. Nicht jede bereits von Windows oder einem anderen Programm belegte Kombination kann verwendet werden.

## Infobereich und Programmende

Nach dem Start läuft btText standardmäßig nur im Windows-Infobereich; das Hauptfenster bleibt zunächst ausgeblendet. Klicken Sie auf das btText-Symbol oder drücken Sie die globale Tastenkombination, um das Hauptfenster anzuzeigen. Das Kontextmenü des Symbols enthält:

- **Textbausteine anzeigen**: Hauptfenster öffnen und fokussieren;
- **Beenden**: btText vollständig schließen.

**Schließen** im Menü des Hauptfensters blendet nur das Fenster aus. Das Programm, die globale Tastenkombination und aktivierte Hotstrings bleiben im Hintergrund verfügbar. Der Menüeintrag **Beenden** beendet btText hingegen vollständig und entfernt das Symbol aus dem Infobereich.

## Daten, Sicherungen und Deinstallation

Die wichtigste Datei ist die SQLite-Datenbank `data.db`. Sichern Sie sie bei Bedarf, während btText geschlossen ist. Eine ausgewählte Datenbank in einem anderen Ordner wird bei der Deinstallation nicht gelöscht.

Wenn btText die Struktur einer älteren Datenbank aktualisieren muss, erstellt es vorher im selben Ordner eine Sicherungskopie. Der Dateiname enthält den ursprünglichen Namen, die bisherige Schemaversion und eine zufällige Zeichenfolge, zum Beispiel `data.db.v5-ab12cd34.bak`. Die Kopie enthält alle Textbausteine. Bewahren Sie sie so geschützt auf wie die Datenbank selbst. Kann btText die Sicherung nicht erstellen oder die Datenbankstruktur nicht eindeutig zuordnen, bleibt die Datenbank unverändert.

### Installierte Version deinstallieren

Deinstallieren Sie btText über **Windows > Installierte Apps**. Die Programmdateien und Verknüpfungen werden entfernt. Danach können Sie entscheiden, ob auch der Ordner `%APPDATA%\btText` mit Einstellungen und Standarddatenbank gelöscht werden soll.

Standardmäßig bleiben Ihre Daten erhalten. Das Löschen kann nicht rückgängig gemacht werden. Sichern Sie bei Bedarf `data.db`, bevor Sie der Löschung zustimmen. Datenbanken außerhalb dieses Ordners bleiben erhalten.

### Portable Version entfernen

Beenden Sie btText und löschen Sie den entpackten Programmordner. Dadurch werden auch eine darin liegende `settings.ini` und `data.db` gelöscht. Sichern Sie die Datenbank vorher, wenn sie noch benötigt wird.

## Barrierefreie Bedienung

btText verwendet native Windows-Steuerelemente, beschriftete Bereiche und Tastaturkürzel. Die wichtigsten Bedienungen sind ohne Maus möglich:

- `Tab` und `Umschalt`+`Tab` wechseln zwischen den Steuerelementen;
- Pfeiltasten bewegen die Auswahl in Kategoriebaum und Textbausteinliste;
- `F2` bearbeitet die aktuelle Auswahl;
- `Entf` löscht die aktuelle Auswahl nach Bestätigung;
- `F3` öffnet die Suche;
- `Eingabe` fügt den ausgewählten Textbaustein ein.

## Fehlerbehebung

### btText startet nicht, weil es bereits ausgeführt wird

Pro Benutzer kann nur eine btText-Instanz aktiv sein. Prüfen Sie den Infobereich und beenden Sie die bereits laufende Instanz oder verwenden Sie den Menüpunkt `Beenden`im Menü `Datei` des Hauptfensters.

### Ein Hotstring wird nicht erweitert

Prüfen Sie:

1. ob in den Einstellungen **Hotstrings aktivieren** eingeschaltet ist;
2. ob das Kürzel exakt einschließlich Groß-/Kleinschreibung eingegeben wurde;
3. ob danach ein Leerzeichen, `Eingabe` oder ein Satzzeichen folgt;
4. ob dem Kürzel tatsächlich ein Textbaustein zugeordnet ist;
5. ob das Zielprogramm ein aktives Texteingabefeld besitzt.

### Das globale Tastenkürzel funktioniert nicht

Wählen Sie in **Einstellungen > Tastatur** eine andere Kombination. Eine bereits belegte Kombination kann nicht registriert werden. Nach dem Ändern des Tastaturlayouts kann Windows eine kurze Neuregistrierung benötigen.

### Die Datenbank lässt sich nicht öffnen

Stellen Sie sicher, dass die Datei existiert, nicht von einem anderen Prozess gesperrt ist und eine gültige btText-Datenbank-Struktur aufweist. Verwenden Sie **Datenbank wechseln**, um eine andere Datei auszuwählen. Eine Datenbank aus einer neueren btText-Version kann von einer älteren Version möglicherweise nicht geöffnet werden.

### Ein Text wird im falschen Fenster eingefügt

Markieren Sie den Textbaustein in btText erst dann, wenn das gewünschte Zielprogramm aktiv ist, oder verwenden Sie das globale Fensterkürzel, um btText zu öffnen und den Fokus anschließend gezielt zurückzugeben. Das Zielprogramm muss während des Einfügevorgangs aktiviert werden können.
