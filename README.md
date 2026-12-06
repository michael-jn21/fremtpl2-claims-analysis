# Schadenprognose in der Kfz-Haftpflicht mit freMTPL2

Wie genau lässt sich der Gesamtschaden eines Versicherungsbestands vorhersagen? Anhand von 678.013 französischen Kfz-Haftpflichtpolicen und 26.444 zugeordneten Einzelschäden vergleiche ich drei Modelle für Schadenhäufigkeit und Schadenhöhe.

Über 1.000 zufällige Aufteilungen in Trainings- und Testdaten beträgt die mittlere absolute Abweichung der einfachen Baseline vom beobachteten Gesamtschaden 16,30 %. Mit Bonus-Malus, Fahreralter und gruppenspezifischen Schadenhöhen sind es 15,70 %. Einen größeren Unterschied machen vier einzelne Großschäden.

## Drei Modelle im Vergleich

Alle drei Modelle schätzen für jede Police die erwartete Schadenanzahl und multiplizieren sie mit einer mittleren Schadenhöhe aus den Trainingsdaten. Die Summe über alle Testpolicen ergibt die Prognose für den Bestand. Im ersten Vergleich liegen 80 % der Policen im Training und 20 % im Test (Seed 42). Der beobachtete Gesamtschaden beträgt im Trainingsbestand 49,43 Mio. € und im Testbestand 10,48 Mio. €.

| Modell | Erwartete Schadenanzahl je Police | Mittlere Höhe je Schaden | Prognose | Abweichung |
|---|---|---|---:|---:|
| Baseline | Schadenrate des Trainingsbestands × Versicherungsdauer | Gesamtmittel | 12,39 Mio. € | +18,26 % |
| Poisson + Ø-Höhe | Poisson-Modell mit Bonus-Malus und Altersgruppe | Gesamtmittel | 12,36 Mio. € | +17,98 % |
| Poisson + Gruppenhöhe | Dasselbe Poisson-Modell | Mittel je Bonus-Malus-Gruppe (< 100, = 100, > 100) | 12,21 Mio. € | +16,56 % |

Das Poisson-Modell berücksichtigt die Versicherungsdauer über den Offset `log(exposure)`. Gemessen an der mittleren Poisson-Deviance verbessert sich die Prognose der Schadenanzahl je Police von 0,25438 (Baseline) auf 0,24611 (Bonus-Malus) und 0,24559 (Bonus-Malus und Altersgruppe). Der zusätzliche Effekt des Alters ist klein. Er zeigt sich auch in allen fünf Durchläufen der Kreuzvalidierung auf den Trainingsdaten.

**Woher kommt die Überschätzung?** Die Baseline erwartet im Test sogar etwas zu wenige Schäden. Der durchschnittliche Trainingsschaden liegt aber bei 2.341 €, gegenüber 1.966 € im Test. Allein der größte Trainingsschaden beträgt 4,08 Mio. €. Lässt man diesen einen Schaden bei der Berechnung der mittleren Schadenhöhe weg, fällt die Überschätzung der Baseline von 18,26 % auf 8,51 %.

![Beitrag zum Prognosefehler je Modell. Bei allen drei Modellen ist der Beitrag der Schadenhöhe positiv und der Beitrag der Häufigkeit leicht negativ.](figures/02_fehlerzerlegung.png)

Für die Zerlegung wird zunächst mit der tatsächlich beobachteten Schadenanzahl je Police und der jeweils geschätzten Schadenhöhe gerechnet. Die Differenz zur beobachteten Schadensumme ergibt den Beitrag der Schadenhöhe. Der Wechsel zur prognostizierten Schadenanzahl ergibt den Beitrag der Häufigkeit.

## Wie stark hängt das Ergebnis von Großschäden ab?

Für jeden der 1.000 Seeds werden die Policen neu im Verhältnis 80/20 aufgeteilt. Innerhalb einer Aufteilung verwenden alle drei Modelle dieselben Trainings- und Testpolicen. Pro Aufteilung gibt es drei Szenarien. Eine Obergrenze von 500.000 € bedeutet etwa, dass jeder höhere Einzelschaden sowohl im Training als auch im Test mit genau 500.000 € eingeht. Die Schadenanzahl bleibt dabei gleich.

Die Tabelle zeigt die mittlere absolute prozentuale Abweichung. Für jeden Testbestand wird der Betrag der Differenz zwischen Prognose und beobachteter Summe durch die beobachtete Summe geteilt. Anschließend werden die Prozentwerte über alle Aufteilungen gemittelt.

| Obergrenze je Einzelschaden | Baseline | Poisson + Ø-Höhe | Poisson + Gruppenhöhe |
|---|---:|---:|---:|
| Ungekappt | 16,30 % | 16,30 % | 15,70 % |
| 1.000.000 € | 8,70 % | 8,70 % | 8,56 % |
| 500.000 € | 6,58 % | 6,58 % | 6,52 % |

Vier der 26.444 zugeordneten Schäden übersteigen 500.000 €, drei davon auch 1 Mio. €. Ob diese Fälle im Training oder im Test landen, hat großen Einfluss auf die Prognose. Bei einer Obergrenze von 500.000 € beträgt der Abstand zwischen Baseline und Gruppenmodell nur noch rund 0,06 Prozentpunkte. Die 6,52 % des Gruppenmodells beschreiben also die Prognose des gekappten Gesamtschadens. Alle 1.000 Aufteilungen verwenden dieselben Ausgangsdaten.

## Datenaufbereitung und Reproduktion

Die Ausgangsdaten bestehen aus einer Tabelle mit einer Zeile je Police und einer zweiten mit einer Zeile je Einzelschaden. Beide sind über die Policennummer `idpol` verknüpft. Die beiden Ausgangstabellen habe ich über Kaggle bezogen ([freMTPL2](https://www.kaggle.com/datasets/karansarpal/fremtpl2-french-motor-tpl-insurance-claims)).

Bei 9.117 Policen weicht die gemeldete Anzahl `claimnb` von der Zahl der zuordenbaren Schadeneinträge ab. Außerdem haben 195 der 26.639 Schadeneinträge keine passende Police. Damit Häufigkeit und Höhe dieselben Schäden abbilden, zähle und summiere ich die zugeordneten Einträge je Police. Ein `LEFT JOIN` erhält auch Policen ohne Schadeneintrag. Sie gehen mit null erfassten Schäden und 0 € erfasster Schadensumme ein. Die SQL-Abfragen und Datenprüfungen stehen in [prepare_policies.sql](prepare_policies.sql).

Die Python-Analyse startet mit den mitgelieferten Dateien `fre_mtpl2_policies.csv` (eine Zeile je Police) und `freMTPL2sev.csv` (Einzelschäden). Die folgenden Befehle im Projektordner installieren die benötigten Pakete und reproduzieren den Vergleich für Seed 42.

```bash
python -m pip install numpy pandas statsmodels scikit-learn matplotlib
python baseline.py
python model_comparison.py
```

`baseline.py` erzeugt den Split für Seed 42 und berechnet die Baseline. `model_comparison.py` verwendet denselben Split für den Modellvergleich und erstellt die Abbildungen. Weitere Grafiken zeigen den [Gesamtschaden im Testbestand](figures/01_gesamtschaden.png) und den [Schadenbetrag je Versicherungsjahr nach Risikogruppe](figures/03_risikogruppen.png).

Die [Zusammenfassung](sensitivity_summary.csv) und die [Ergebnisse je Seed](sensitivity_seeds.csv) sind bereits enthalten. Der vollständige Lauf lässt sich mit `python sensitivity_analysis.py` wiederholen.
