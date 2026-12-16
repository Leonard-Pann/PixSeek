algo:

On veux compresser le plus possble des immage tout en gardant la meilleur qualité possible dans un certaine budjet de temps.

Choix du codec: JXL si présent sur la machine, sinon avif si présent sinon heif (h265) si présent sinon Erreur: Aucun d'encodeur compatible n'a été trouvé.
Si codec d'entrée est jpg => on explore en plus la piste jxl lossless (si jpx est disponible sur la machine)

Ensuite on va calculer le budjet de temps selon ce tableau:
Budjet de temps: 
| Codec | Perceptual Lossless | Quality | Best Compression |
|---|---:|---:|---:|
| JXL | **18s** | **9s** | **18s** |
| AVIF | **18s** | **13.5s** | **9s** |
| HEIF | **9s** | **9s** | **18s** |

On veut trouver les paramètres de codec idéal pour gagner un maximum de place.

Pour cela on va encoder l'image entiere ou des régions de l'image avec des parametres d'encodeur initial, puis amélioré ces parametres pour trouver des paramètres d'encodeur plus optimaux.
Paramètre initiaux
| Mode | Distance JXL initiale | Qualité AVIF initiale | Qualité HEIF initiale | Chroma AVIF initiale | Remarque |
|---|---:|---:|---|
| Perceptual Lossless | `0.5` | `85` | `65` | `444` | Si codec d'entrée est jpg => Tester également le jxl en lossless |
| Quality | `1.0` | `70` | `50` | `420` | - |
| Best Compression | `2.0` | `60` | `45` | `420` | - |

Note: Si l'image possède de la transparence, alors on la garde. On garde aussi le format de couleur de l'image oiginale, on garde la meme profondeur de couleur, la meme résolution, ect.

Pour savoir si on va faire nos tests d'encodeur sur l'image entière ou sur des régions de l'image, on utilise le tableau suivant:
| Nombre de pixels | Nombre de régions |
|---|---|---|
| **≤ 1 MP** | 1 (image entière) |
| **1 à 3 MP** | 2 |
| **3 à 6 MP** | 4 |
| **6 à 9 MP** | 6 |
| **> 9MP** | round(0.5 + p^0.83) (où p est le nombre de mégapixel) |

Les région sont des carrés de taille 384 × 384 pixels encodés, 320 × 320 évalués. Pour choisir les n régions dans l'image, on utilise un algorythme naif => découper l'image en n blocks de meme taille (a 1 pixel près), donc soit coupe l'image en 2 selon l'axe le plus grand, soit l'image en 4 soit l'image en 6 => 3 blocks sur le grand axe et 2 sur le petit. Puis prends 384 x 384 pixels au centre de chaque blocks.

Ensuite on encode nos n régions avec l'encodeur choisi et les paramètres initiaux.

On calcule le score de qualité des n région(s): ce score est le minimum du score SSIMULACRA2 des n région(s) (ou le score SSIMULACRA2 de l'image entière si l'image fait moins de 1MP)
On le compare au tableau suivant :
| Paramètre | Perceptual Lossless | Quality | Best Compression |
|---|---:|---:|---:|
| SSIMULACRA2 (si image complète) | **88.5** | **81.15** | **69** |
| SSIMULACRA2  (sur plusieurs régions) | **85.45** | **74.12** | **64.89** |

Ensuite on optimise les parametres:
- qualité insuffisante : diminuer la distance JXL ou augmenter la qualité AVIF ou changer paramètre HEIF
- qualité trop suffisante : essayer un réglage plus compressant

Et on recommence, on ne s'arrete que si:
- Convergeance du paramètre de l'encodeur
- On test sur des régions et que a dépassé 80% de notre budjet temps
- On a utiliser tout nos essaie

Note: Un essai est l’évaluation d’un réglage sur l’image entière, ou sur l’ensemble des régions sélectionnées.
Note: On ne prend pas en compte l'essai en jxl lossless en mode Perceptual Lossless + codec d'entrée jpg

Pour savoir le nombre d'essai, on se reporte au tableau suivant:
| Mode | Nombre d'essai maximum |
|---|---:|
| Perceptual Lossless | 3 | 
| Quality | 4 |
| Best Compression | 5 |

Voici maintenant l'algo d'optimisation des paramètre des différents codec:
    Optimisation JXL :
        distance minimal (noté dmin) = 0.05
        distance maximal (noté dmax) = 8
        tolérance de convergeance: 5%
        pas d'optimisation p = 1.5

        Tant que vous n’avez pas encadré le seuil
        Après un essai à la distance d :
        - Si la qualité est suffisante :
            dsuivant = min(p * d, dmax)
        - Si la qualité est insuffisante :
            dsuivant = max(d / p, dmin)

        Une fois le seuil encadré, on teste le milieu géométrique :
            dsuivant = sqrt(dprecedent * d)
    Si on a abs(1 - (dsuivant/d)) <= 0.05 alors on a convergé => on s'arrete

    Optimisation AVIF et HEIC :

    | Paramètre | AVIF | HEIC avec x265 |
    |---|---:|---:|
    | Qualité minimale (qmin) | `1` | `1` |
    | Qualité maximale (smax) | `99` | `100` |

    pas d'optimisation p = 8

    Tant que vous n’avez pas encadré le seuil
    Après un essai avec une qualité q :
        - Si la qualité est suffisante :
            qsuivant = max(q - p, qmin)
        - Si la qualité est insuffisante :
            qsuivant = min(q + p, qmax)

        Une fois le seuil encadré, on teste le milieu géométrique :
            on pose qok = q si q passe sinon qok = qprecedent si qprecedent passe
            on pose qko = q si q ne passe pas sinon qko = qprecedent si qprecedent ne passe pas
            qsuivant = ceil((qko + qok) * 0.5)
        Puis:
            - si le résultat passe => qok = qsuivant
            - sinon => qko = qsuivant

    Si on a abs(qok - qko) <= 1 alors on a convergé => on s'arrete


Apres avoir fait tout nos essais, on va choisir l'image de sortir de l'algorithme.

Si nos essaies était sur une seule région (image entière) on garde l'image encodé de nos essais la plus légère (en incluant le jxl lossless si percetual lossless + jpg en entrée) qui combine toutes ces conditions:
- Condition de qualité:
| Paramètre | Perceptual Lossless | Quality | Best Compression |
|---|---:|---:|---:|
| SSIMULACRA2 de l'image encodé | **>=90** | **>=80** | **>=70** |
- Condition de compression
| Paramètre | Perceptual Lossless | Quality | Best Compression |
|---|---:|---:|---:|
| Gain relatif minimal | **5 %** | **10 %** | **15 %** |
| Gain absolu minimal | **16 Kio** | **32 Kio** | **64 Kio** |

Note: Si plusieurs images encodé pendant les tests valide cest conditions, alors on choisi la plus petite en taille. Si aucune image ne valides ces condition, alors on renvoie l'image initial.
Note2: Pas besoin de réencodé des images a cette étape, les images ont déjà été réencodées pendant les tests.


Si nos essaies était sur une plusieurs régions, on choisi les paramètre d'encodeur qui a un score de qualité (rappel: cest le minimum des SSIMULACRA2 des n régions) suffissant selon le tableau suivant:
| Paramètre | Perceptual Lossless | Quality | Best Compression |
|---|---:|---:|---:|
| score de qualité (minimum des SSIMULACRA2 des n régions) | **>=85** | **>=75** | **>=65** |

Si plusieurs paramètres d'encoder valide le tableau, on prend les paramètre d'encodeur qui (logiquement) compresseront plus l'image puis on encode toute l'image avec ces parametres d'encodeur, cette image est une image candidate.

Si on a testé lencodeur jxl en lossless jxl (si percetual lossless + jpg d'entrée) alors on l'ajoute aussi en tant que image candiate.

On renvoie l'image candidate la plus légère qui valide ses conditions:
- Condition de qualité:
| Paramètre | Perceptual Lossless | Quality | Best Compression |
|---|---:|---:|---:|
| SSIMULACRA2 de l'image candidate | **>=84** | **>=74** | **>=64** |
- Condition de compression:
Paramètre | Perceptual Lossless | Quality | Best Compression |
|---|---:|---:|---:|
| Gain relatif minimal | **5 %** | **10 %** | **15 %** |
| Gain absolu minimal | **16 Kio** | **32 Kio** | **64 Kio** |

Si il n'y a aucune image candidate ou que aucune ne valide ces conditions, alors on renvoie l'image initial.