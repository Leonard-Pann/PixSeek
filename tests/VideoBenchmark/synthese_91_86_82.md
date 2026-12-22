## Quels réglages choisir maintenant ?

**La série AV1 à QP constant est la seule qui permette de vérifier le nouveau score sur les vidéos entières.** Sur ses 15 vidéos, les gains moyens par fichier sont de 33,76 %, 51,61 % et 61,05 %. Sur les 60 vidéos du benchmark, 178 des 720 recherches de référence peuvent être rejouées jusqu’à l’arrêt, et seulement 104 donnent aussi la décision finale dans le même journal. Recalculer le score change la direction de recherche dès qu’un essai auparavant refusé devient admissible.

### Points de départ pour une comparaison contrôlée

Les q₀ ci-dessous sont des hypothèses de départ. Je privilégie les valeurs testées sur 60 sources proches des seuils, avec une valeur intermédiaire à essayer lorsque les deux valeurs disponibles encadrent la cible de loin. Les pas et le GOP de 4 s restent les témoins historiques. Aucune combinaison n’est démontrée optimale.

| Encodeur et profil témoin | q₀ pour 91 | q₀ pour 86 | q₀ pour 82 | Pas témoin | Motif |
|---|---:|---:|---:|---:|---|
| AV1 NVENC P4, HQ, VBR, CQ | 26–31 | 33–38 | 38–43 | 5 | Sur les fenêtres Q/B, 26 donne 93,19 et 31 donne 90,46. À 38, l’essai sur 60 sources est en P2. Refaire 38 en P4 pour isoler q. |
| HEVC NVENC P4, HQ, VBR, CQ | 22–26 | 28–32 | 32–36 | 4 | À 28, S moyen vaut encore 87,67. Au-delà, les 60 sources ne sont pas couvertes. |
| x265 ultrafast, pools 6, CRF | 15 | 18–23 | 23 | 5 | À 23, la moyenne de 82,00 masque 27 échecs sur 60 au seuil 82. |
| VP9 realtime 6, CRF | 23 | 30 | 34–40 | 7 | À 44, seulement 18 vidéos sur 60 atteignent 82. À 30, elles sont 50. |

Une moyenne proche de la cible ne suffit pas pour choisir q₀. Il faut aussi compter les essais nécessaires pour retrouver un réglage admissible. Les plages proposées n’ont pas toutes été testées sur le même profil. Les q du tableau ne sont pas convertibles directement en QP de la section 1.

| Paramètre | Observation utile | Décision proposée |
|---|---|---|
| N et L | À durée utile identique, 8 × 0,5 s ramène l’erreur absolue moyenne de 0,92 à 0,40 point face à 4 × 1 s. La sélection des fenêtres est simulée sur les 180 versions. | Comparer ces deux plans en encodage réel. Ajouter 8 × 1 s pour PL. Le coût réel de 8 × 0,5 s reste à mesurer avec les marges. |
| Plafond | En VP9 à 86, passer de deux à quatre essais donne 11 succès au lieu de 6 sur 14 paires, avec 4,04 s de recherche en plus. | Garder quatre essais comme témoin. Aucune preuve d’un optimum commun à tous les encodeurs. |
| Pas p | La plupart des q nécessaires aux pas alternatifs sont absents. Certains rejeux n’atteignent jamais le deuxième essai. | Comparer les trois pas du §4 sur les mêmes vidéos. Ne pas retenir le pas au plus petit temps apparent. |
| Budget | En AV1 à 91, passer de s = 2 à s = 1 autorise un deuxième essai sur 56 vidéos au lieu de 52. Le gain final des quatre cas supplémentaires est inconnu. | Garder la base 10 s et 15 % de réserve comme témoins. Comparer s = 1 et 2 en matériel, 0,5 et 1 en CPU, séparément par définition. |
| Effort, AQ et multipasse | Sur trois sources, en AV1 à q = 26, P4 et P6 donnent 309,19 et 308,35 ko utiles pour des scores voisins. | Conserver P4 comme témoin. Les résultats ne justifient pas de changer le tune, le mode de débit ou les options AQ. |
| Audio et profondeur | La grille visuelle copie l’audio et encode en 10 bits. Les profils historiques utilisent Opus 96 kbit/s et conservent la profondeur. | Uniformiser ces paramètres avant toute comparaison entre constqp et VBR. |

**Pourquoi les anciens gains changent-ils si peu entre 86 et 82 au §3 ?** La grille historique avait déjà arrêté la recherche à des qualités plus élevées. En AV1, les mêmes 58 candidats satisfont les deux seuils, avec S moyen de 88,94. Le gain minimum de 15 % écarte un fichier supplémentaire en Best. Les archives ne mesurent donc pas le potentiel supplémentaire d’une recherche poursuivie vers 82.
