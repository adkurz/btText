# Änderungsprotokoll für btText

## [Unveröffentlicht] 

- Verbessert: Der Einstellungsdialog ist jetzt nativ und bietet eine verbesserte Barrierefreiheit.

## [v1.3.3] 21.12.2026

- Geändert: btText verwendet wieder Inno Setup. Beim Update bleiben der bisherige Installationsordner sowie die Einstellungen für Autostart und Desktop-Verknüpfung erhalten.

- Geändert: btText lehnt konkurrierende Hotstrings beim Speichern ab. So können `adr` und `adr.privat` nicht zusammen verwendet werden, weil der Punkt bereits `adr` auslösen würde. `adr` und `adresse` funktionieren weiterhin zusammen. Beim Start weist btText auf bestehende Konflikte hin und lässt die gespeicherten Kürzel unverändert.

- Geändert: Alle Abhängigkeiten wurden aktualisiert.

- Geändert: Vor der Aktualisierung einer älteren Datenbank prüft btText deren Struktur und legt im selben Ordner eine Sicherungskopie mit der Endung `.bak` an. Ist die Struktur unklar oder schlägt die Sicherung oder die Aktualisierung fehl, bleibt die Datenbank unverändert.

- Behoben: Beim Öffnen einer aus einem SQL-Dump wiederhergestellten aktuellen btText-Datenbank bleiben die Kategoriehierarchie, Hotstrings und Markdown-Einstellungen auch dann erhalten, wenn die Schemaversion fehlt.

- Behoben: Nach dem Anlegen eines Textbausteins in der aktuellen Kategorie ist nur der neue Baustein ausgewählt. So fügt die Eingabetaste den neuen Text ein. Bei Mehrfachauswahl bleiben die Eingabetaste und F2 ohne Wirkung.

- Behoben: Gelöschte Hotstrings werden auch dann nicht mehr erweitert, wenn das Neuladen fehlschlägt. In diesem Fall zeigt btText eine Fehlermeldung an und setzt die automatische Erweiterung aus, bis die Hotstrings wieder geladen werden können.

- Behoben: Kann btText nach dem Einfügen vorübergehend nicht prüfen, ob der Textbaustein noch in der Zwischenablage liegt, behält es die Sicherung und versucht die Wiederherstellung erneut. Inzwischen kopierte Inhalte bleiben erhalten.

- Behoben: Wenn sich die Zwischenablage beim Aktivieren des Zielfensters ändert, bricht btText das Einfügen ab. Der neu kopierte Inhalt bleibt erhalten. Bei einer automatischen Erweiterung bleibt auch der eingegebene Hotstring stehen.

- Behoben: Wenn nach einem Hotstring schnell weitergetippt oder eine Variablenabfrage abgebrochen wird, bleibt das eingegebene Leerzeichen oder Satzzeichen erhalten. Das Drücken der Umschalttaste allein bricht die Erweiterung nicht mehr ab.

- Behoben: Kann btText einen Markdown-Textbaustein nicht konvertieren, zeigt es bei der Vorschau, beim Kopieren, beim Einfügen und bei Hotstrings eine Fehlermeldung an. Die Zwischenablage bleibt unverändert. Beim manuellen Einfügen bleibt das Hauptfenster geöffnet, bei einer automatischen Erweiterung bleibt das Kürzel stehen.

## [v1.3.2] 01.11.2026

- Geändert: Tab ist kein Endezeichen für Hotstrings mehr. Tab und Umschalt+Tab werden unverändert an die Zielanwendung weitergegeben und setzen die Kürzelerkennung zurück, damit im nächsten Eingabefeld keine versehentliche Erweiterung erfolgt.

- Behoben: Bei schnell aufeinanderfolgenden Einfügungen und Hotstring-Erweiterungen liest `{{clipboard}}` den vorherigen Benutzerinhalt statt des temporären Textbausteins aus der Zwischenablage. Neuere Kopien aus anderen Anwendungen haben Vorrang; das Lesen der Variable verändert die Zwischenablage nicht.

- Behoben: Wird btText kurz nach dem Einfügen eines Textbausteins oder einer Hotstring-Erweiterung beendet, stellt es den vorherigen Zwischenablageinhalt vor dem Schließen wieder her. Neuere Kopien aus anderen Anwendungen bleiben erhalten.

- Behoben: Nach dem Öffnen von btText über den Infobereich werden Textbausteine in die zuletzt aktive Anwendung eingefügt, auch wenn bei verborgenem btText die Anwendung gewechselt wurde. Taskleiste, Desktop und zugehörige Hilfs- und Menüfenster werden nicht als Einfügeziele verwendet.

- Behoben: Metafile-Grafiken im vorherigen Zwischenablageinhalt werden nach dem Einfügen eines Textbausteins oder einer Hotstring-Erweiterung korrekt wiederhergestellt.

- Behoben: Hotstrings mit Input-Variablen werden nach dem Bestätigen des Eingabedialogs wieder im ursprünglichen Zielfenster ausgeführt und ersetzen dort das eingegebene Kürzel. Das funktioniert ohne Zeitlimit für die Eingabe und ohne Fokusverwerfungen beim Wechsel von Fenstern. Das ursprüngliche Eingabefeld wird wieder fokussiert, sofern es noch vorhanden ist. Geschlossene oder wiederverwendete Zielfenster werden weiterhin abgewiesen.

- Behoben: Hotstrings funktionieren auch in Anwendungen, deren Eingabefeldfokus Windows nicht bereitstellt. Die Identität des Zielfensters wird vor dem Einfügen weiterhin geprüft. Bei Hotstrings ohne Eingabedialog sichern außerdem der verfügbare Feldfokus und zwischenzeitliche Tastatur- und Mausaktionen die Ersetzung ab.

## [v1.3.1] 27.10.2026

- Geändert: Große Textbausteinlisten werden jetzt schneller sortiert, indem die Sortierschlüssel für Gewicht und Name einmal pro Vorgang vorbereitet werden. Die bisherige Sortierreihenfolge, Auswahl und der Fokus bleiben erhalten.

- Geändert: Große Markdown-Textbausteine mit vielen Absätzen werden jetzt schneller in Form von reinem Text aufbereitet. Zeilenumbrüche und Einrückungen bleiben dabei erhalten.

- Geändert: Beim Kopieren, Verschieben oder Löschen mehrerer Textbausteine werden der Kategorienbaum und die Hotstrings jetzt nur einmal pro Vorgang aktualisiert. Wiederholte vollständige Neuladungen für jeden einzelnen Textbaustein entfallen.

- Geändert: Update auf Python 3.15.2.

- Behoben: Fehlerhafte oder nicht lesbare Einstellungen setzen die Datenbankauswahl und Datenschutzeinstellungen nicht mehr zurück. btText meldet den Fehler und beendet sich, ohne die Einstellungsdatei zu überschreiben.

- Behoben: Verzögerte Hotstring-Erweiterungen werden jetzt abgebrochen, wenn Sie weitertippen oder das Zieleingabefeld wechseln. Dadurch werden zwischenzeitlich eingegebener Text und Inhalte anderer Eingabefelder nicht mehr ersetzt.

- Behoben: Die Schaltflächen zum Kopieren des Pfads, Öffnen des Ordners und Schließen des Datenbankpfad-Dialogs werden jetzt ohne Überlappungen angeordnet.

- Behoben: Hotstrings behalten jetzt das ursprünglich eingegebene Satzzeichen bei, auch wenn Modifikatortasten während einer Variablenabfrage losgelassen werden. Beim Abbrechen der Abfrage wird ebenfalls das richtige Zeichen wiederhergestellt.

- Behoben: Eine beim Beenden eines Hotstrings mit Satzzeichen wie ? noch gedrückte Umschalttaste verändert die Einfügetastenkombination nicht mehr. Dadurch wird kein Steuerzeichen mehr anstelle des Textbausteins eingefügt.

- Behoben: Wenn das Einfügen eines Textbausteins oder eine Hotstring-Erweiterung fehlschlägt und sich der vorherige Zwischenablageinhalt nicht sofort wiederherstellen lässt, versucht btText die Wiederherstellung jetzt automatisch erneut. Neue Zwischenablageinhalte anderer Anwendungen bleiben dabei erhalten.

- Behoben: Datenbanken mit fehlenden Pflichtspalten werden jetzt beim Öffnen mit einer Fehlermeldung abgewiesen, die die fehlenden Spalten nennt. Dadurch scheitert btText nicht mehr beim Aufbau des Hauptfensters. Anschließend kann eine andere Datenbank ausgewählt werden.

- Behoben: Drag-and-drop akzeptiert jetzt nur aktive interne Verschiebevorgänge für Kategorien und Textbausteine. Aus anderen Anwendungen gezogener Text kann keine unbeabsichtigten Verschiebungen oder Fehler mehr auslösen.

- Behoben: Hotstrings mit mehr als 256 Zeichen werden beim Speichern jetzt mit einer verständlichen Fehlermeldung abgewiesen. Dadurch lassen sich keine Kürzel mehr speichern, die nicht erweitert werden können. Die Eingaben im Editor bleiben zur Korrektur erhalten.

- Behoben: Mit Strg+Alt eingegebene Zeichen wie der umgekehrte Schrägstrich (`\`) auf einer deutschen Tastatur funktionieren jetzt ebenso wie mit AltGr eingegebene Zeichen als Hotstring-Endezeichen.

- Behoben: Beim Einfügen von Textbausteinen über die Oberfläche oder einen Hotstring bleiben maximierte Fenster und Windows-Snap-Anordnungen erhalten. Das Zielfenster wird nicht mehr auf seine vorherige normale Größe und Position zurückgesetzt.

## [v1.3.0] 25.10.2026

- Hinzugefügt: Textbausteine können nun optional mit einfachem Markdown formatiert werden. Beim Einfügen werden sie nicht nur als Reintext, sondern auch als HTML und RTF ausgegeben, sodass die Formatierung beibehalten wird, sofern sie vom Zielprogramm unterstützt wird. Dies ermöglicht einfache Formatierungen (Fettdruck, Kursivschrift usw.), Links und Zitate.

- Geändert: Update auf Python 3.15.

- Geändert: Update der Abhängigkeiten.

- Geändert: Auf UPX zur Kompression der Programmdateien wird zu Gunsten einer höheren Geschwindigkeit verzichtet.

- Behoben: Die Datenschutzeinstellungen für den Windows-Zwischenablageverlauf und die Cloud-Synchronisierung werden jetzt auch bei Fehlern beim Kopieren oder Einfügen eingehalten.

- Behoben: Prozentzeichen im Datenbankpfaden lösen keine unerwarteten Probleme mehr aus.

- Behoben: Bei aktivierten Hotstrings wurden Akzentzeichen wie ´ doppelt eingefügt, statt mit dem folgenden Buchstaben kombiniert zu werden (z. B. zu é).

- Behoben: Ein Timing-Fehler beim Einfügen von Textbausteinen konnte dazu führen, dass neue Zwischenablageinhalte anderer Anwendungen verloren gingen und durch ältere Inhalte ersetzt wurden.

- Behoben: Der Installer kann nun nicht mehr versehentlich portable Versionen von btText aktualisieren, was zu Datenverlust führen konnte.

## [v1.2.1] 23.08.2026

- Verbessert: Der Installer achtet nun darauf, das btText nicht in einen bereits vorhandenen Ordner installiert wird, welcher nicht btText selbst enthält. Neuinstallation und Aktualisierungen sind weiterhin problemlos möglich.

- Behoben: Hotstrings sind nun zuverlässiger bei verschiedenen Systemereignissen, beim Wechsel von Fenstern und im Zusammenhang mit Modifikatortasten (STRG, Alt, Umschalt).

- Behoben: Das Einfügen in andere Anwendungen prüft nun zuverlässig, ob das Fenster noch existiert.

- Behoben: Beim Ändern der globalen Tastenkombination wurde unter Umständen ein irreführender Fehler angezeigt.

## [v1.2] 22.08.2026

- Hinzugefügt: Der Dialog **Variable einfügen** zeigt jetzt, sofern möglich, eine Vorschau der aktuell ausgewählten Variable an.

- Hinzugefügt: Es existiert nun eine Einstellung, um einen Sound bei der Erweiterung eines Hotstrings abzuspielen.

- Geändert: Der Installer verwendet nun NSIS, ein Upgrade ist problemlos möglich.

- Behoben: Ist die Sprache auf den Systemstandard festgelegt, werden Sprachabhängige Variablen, etwa Datum und Uhrzeit, in der aktuell eingestellten Sprache des Betriebssystems ausgegeben, auch wenn noch keine passende btText-Übersetzung existiert.

## [v1.1] 10.08.2026

- Hinzugefügt: Neues Variablensystem, um bestimmte Werte, wie Datum, Uhrzeit oder interaktiv abgefragte Werte, beim Einfügen von Textbausteinen automatisch auszufüllen. Weitere Informationen sind im Benutzerhandbuch nachzuschlagen.

- Hinzugefügt: Der Name der aktiven Datenbank wird jetzt in der Titelleiste angezeigt.

- Hinzugefügt: Der vollständige Pfad der aktiven Datenbank kann jetzt im Datei-Explorer angezeigt, kopiert und geöffnet werden.

- Hinzugefügt: Einstellung des Installationsprogramms, um btText nach der Anmeldung automatisch zu starten.

- Geändert: Die Suche berücksichtigt nun auch Hotstrings.

- Behoben: Hotstring-Erweiterung bei nicht verfügbaren Zwischenablageformaten ist nun möglich.

- Behoben: Hotstring-Erweiterungen und andere temporäre Einfügevorgänge werden jetzt zuverlässig daran gehindert, im Windows-Zwischenablageverlauf gespeichert oder über die Cloud-Zwischenablage synchronisiert zu werden. Die Datenschutzeinstellungen der Zwischenablage gelten nur, wenn Textbausteine explizit über das Kontextmenü oder Strg+Umschalt+C kopiert werden.

- Behoben: Wenn die Liste der Textbausteine nach dem Ändern einer Kategorie fokussiert wird, erhält der erste Listeneintrag jetzt korrekt den Fokus.

- Behoben: Das Installationsprogramm kann btText jetzt für ein Upgrade schließen.

## [v1.0] 02.08.2026

Erste Version
