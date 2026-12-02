# Changelog

Alle wesentlichen Änderungen an **Fontis** werden in dieser Datei dokumentiert.

Das Format orientiert sich an [Keep a Changelog](https://keepachangelog.com/de/1.1.0/), und das Projekt nutzt [Semantic Versioning](https://semver.org/lang/de/).

## [1.1.0] – 2026-12-02

### Neu
- **Portable Windows-Edition (All-in-One):** Vorgefertigte `Fontis-v1.1.0-Windows-Portable.zip` über GitHub Releases – sofort lauffähig per Doppelklick auf `Fontis.exe` ohne Installation, ohne Admin-Rechte, ohne Python/Node.js und mit vollständig eingebettetem Offline-Sprachmodell für die semantische Suche (keinerlei Internetzugriff im Betrieb).
- **Live-Fortschrittsbalken für die semantische Suche:** Bei der erstmaligen Berechnung des semantischen Suchindex zeigt die Suchleiste nun einen Live-Fortschrittsbalken mit aktuellem Datensatz-Zähler an; gleichzeitig wurde das Timeout für größere Archive erhöht.
- **Universelles App-Icon:** Abgerundete App-Kachel mit hellem Verlauf und feinem Rand, sodass das Fontis-Logo sowohl auf hellen als auch auf dunklen Flächen (z. B. dunkle Windows-Taskleiste, Dark Mode, Explorer) gestochen scharf sichtbar bleibt.
- **Automatisierte Qualitätssicherung & CI:** Neue End-to-End-API-Tests, 1.000-Datensätze-Stresstest, Backend-Static-Check sowie GitHub-Actions-CI-Workflow.

### Behoben
- **Findbuch-PDF:** Absturz (HTTP 500) bei typografischen Sonderzeichen außerhalb von Latin-1 (`„…“`, `–`, `€`) im Inhaltsverzeichnis sowie große Seitenlücken bei sehr langen Datensätzen behoben.
- **Suche:** Kurze Suchen (< 3 Zeichen) mit deutschen Umlauten (`Ä/Ö/Ü`), Bestandsfilterung, Signatur-Priorisierung, mehrteilige Laufzeit-Spannen und Vorschau-Bereinigung korrigiert.
- **Import & Export:** Einspaltigen CSV-Import abgesichert, ID-Neuzuordnung und FTS-Duplikate bei mehrfachem JSON-/EAD-Append behoben und EAD-XML-Titelerkennung inkl. XML-Deklaration verbessert.
- **Windows-Stabilität & Backups:** Offene SQLite- und PyMuPDF-Dateihandles sauber geschlossen (`WinError 32`-Schutz), Backup-Kollisionen innerhalb derselben Sekunde verhindert und Dateinamen-Validierung gehärtet.
- **Oberfläche:** Persistenz beim Übernehmen von Feldwerten („Wert übernehmen“) und beim Umschalten von Auswahllisten sowie Drag & Drop auf die oberste Baumebene repariert.

## [1.0.0] – 2026-11-25

Erste freie Open-Source-Veröffentlichung von **Fontis** als eigenständige, lokale Desktop-Anwendung unter der MIT-Lizenz.

### Funktionen
- **Archivtektonik & Bestandsbaum:** Beliebig tief verschachtelbare Bestände und Unterbestände mit Drag & Drop zum Verschieben und Sortieren.
- **Freie Eingabemasken:** Felder per Doppelklick anlegen, frei verschieben, skalieren, duplizieren, mit Auswahllisten versehen und automatische Fachfunktionen nutzen (Laufzeit-Auswertung, Sperrfrist-/Schutzfrist-Warnung, Signatur-Hochzählung).
- **Lokale Digitalisate:** Bilder, PDFs (inkl. Vorschaubild), Videos, Audio und Dokumente direkt am Datensatz verwalten – gespeichert im Ordner `digitalisate/` neben der jeweiligen `.db`-Datenbank.
- **Volltext- & semantische Suche:** Schnelle SQLite-FTS5-Trigram-Suche mit Jahres-Zeitraumfilter sowie optionaler lokaler semantischer Suche (`fastembed`) ohne Cloud-API.
- **Integrierte Rechtschreibprüfung:** Deutsche Rechtschreibprüfung direkt in den Textfeldern mit Korrekturvorschlägen und datenbankbezogenem Benutzerwörterbuch.
- **Findbuch-PDF-Export:** Druckfertige Findbücher für das gesamte Archiv oder einzelne Bestände (optional mit Ausblendung gesperrter Einheiten).
- **Import & Export:** Vollständiger Datenaustausch als JSON, Excel-kompatibles CSV und EAD-XML – jeweils mit automatischem Sicherheits-Backup vor jedem Import.
- **Lokale Backups & Mehrdatenbank-Betrieb:** Beliebige SQLite-Archive anlegen oder wechseln (inkl. Sperrdatei-Schutz), automatische Backups alle 48 Stunden (Rotation der letzten 15 Sicherungen) sowie manuelle Sicherung und Wiederherstellung.
- **Desktop-Bedienung:** Natives Anwendungsfenster (`pywebview`), frei verschiebbare Schnellzugriffsleiste, vollständige Menüleiste und Tastaturkürzel (`Strg+N`, `Strg+←/→`, `Strg+J`, `Strg+F`, `Strg+B`, `Strg+Entf`, `F1`, `F2`, `F11`).
