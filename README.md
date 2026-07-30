# Filtre d'offres d'emploi

Script Python qui lit un CSV d'offres d'emploi, ne garde que celles contenant
vos mots-clés, et produit une synthèse Markdown triée par date avec des liens
cliquables.

Aucune dépendance : bibliothèque standard Python 3.7+ uniquement.
Testé sous Python 3.14.6 sur Windows 11.

## Installation

```bash
git clone <votre-repo> && cd filtre-offres-emploi
```

Rien à installer. Vérifiez juste votre version de Python :

```bash
python --version
```

## Format du CSV attendu

Une ligne d'en-tête est **obligatoire** et doit contenir ces cinq colonnes
(l'ordre est libre, la casse et les accents sont ignorés) :

| Colonne | Contenu | Obligatoire |
|---------|---------|-------------|
| `titre` | Intitulé du poste | oui — sinon la ligne est ignorée |
| `entreprise` | Nom de l'employeur | non |
| `ville` | Localisation | non |
| `lien` | URL `http://` ou `https://` | non |
| `date` | Date de publication | non |

Exemple :

```csv
titre,entreprise,ville,lien,date
Développeur Python Senior,Acme Corp,Paris,https://exemple.com/offre/1,2026-07-28
Data Engineer,DataFlow SAS,Lyon,https://exemple.com/offre/2,15/07/2026
```

Le délimiteur (`,` `;` tabulation `|`) est détecté automatiquement, ainsi que
l'encodage (UTF-8 avec ou sans BOM, CP1252, Latin-1) — les exports Excel
français passent donc sans conversion préalable.

Formats de date reconnus : `AAAA-MM-JJ`, `JJ/MM/AAAA`, `JJ-MM-AAAA`,
`AAAA/MM/JJ`, `JJ.MM.AAAA`, `AAAA-MM-JJTHH:MM:SS`.

### Dates relatives à la Indeed / HelloWork

Vous pouvez **coller la mention relative telle quelle** — « il y a 3 jours » —
sans la convertir à la main : le script la transforme en date absolue par
rapport au jour où vous lancez la commande.

| Mention dans le CSV | Interprétation |
|---------------------|----------------|
| `publiée à l'instant`, `à l'instant`, `maintenant` | aujourd'hui |
| `aujourd'hui` | aujourd'hui |
| `il y a 30 minutes`, `il y a 2 heures` | aujourd'hui |
| `hier` | J-1 |
| `avant-hier` | J-2 |
| `il y a 3 jours`, `il y a un jour` | J-3, J-1 |
| `il y a 2 semaines`, `il y a une semaine` | J-14, J-7 |
| `il y a 1 mois` | J-30 *(approximation)* |
| `il y a 1 an` | J-365 *(approximation)* |
| `il y a plus de 30 jours`, `il y a 30+ jours` | J-30 |

La casse, les accents, l'apostrophe typographique (`aujourd’hui`) et un préfixe
comme « Publiée » sont sans importance. Les nombres en lettres (`un`, `une`,
`deux`... `dix`, `quinze`, `trente`) sont acceptés.

Ces dates étant **approximatives par nature**, elles sont marquées d'un `*`
dans le tableau du rapport, et leur nombre est indiqué en en-tête. Les mois et
les années sont convertis en 30 et 365 jours : suffisant pour trier, mais ce
n'est pas la date de publication exacte.

Une mention non reconnue ne bloque rien : l'offre est conservée et classée en
fin de liste, comme pour toute date illisible.

## Utilisation

Avec la liste de mots-clés définie dans le script :

```bash
python filtre_offres.py exemple_offres.csv
```

En passant les mots-clés en ligne de commande (remplace la liste du script) :

```bash
python filtre_offres.py offres.csv -m python -m "data engineer" -m alternance
```

### Options

| Option | Effet |
|--------|-------|
| `-o`, `--sortie FICHIER` | fichier Markdown de sortie (défaut `synthese_offres.md`) |
| `-m`, `--mot-cle MOT` | un mot-clé ; répétable, remplace la liste du script |
| `--croissant` | trie du plus ancien au plus récent (défaut : plus récent d'abord) |
| `--strict` | code de sortie 1 si des anomalies ont été détectées |
| `-h`, `--help` | aide |

## Définir vos mots-clés

Ouvrez `filtre_offres.py` et modifiez la liste en haut du fichier :

```python
MOTS_CLES = [
    "alternance",
    "alternant",        # alternant, alternante
    "apprenti",         # apprenti, apprentie, apprentissage
    "technicien",       # technicien, technicienne
    "informatique",
    "réseau",           # réseau, réseaux, réseautage
    "système",          # système, systèmes
    "cyber",            # cyber, cybersécurité, cyberdéfense
    "sécurité",         # sécurité, sécurités, cybersécurité
    "support",
    "administrateur",   # administrateur, administrateurs
    "infra",            # infra, infrastructure, infrastructures
    "IT",               # acronyme : mot entier uniquement
]
```

La recherche est **insensible à la casse et aux accents** : `developpeur`
trouve `Développeur`. Elle porte sur les colonnes `titre`, `entreprise` et
`ville` — modifiez `COLONNES_RECHERCHE` pour changer ce périmètre. Si des
noms d'entreprise déclenchent trop de faux positifs (une société nommée
« Systèmes Informatiques » correspond à deux mots-clés), réduisez-la à
`["titre"]`.

Une offre est retenue dès qu'**un seul** mot-clé correspond (logique OU). Les
mots-clés trouvés sont listés dans le rapport, ce qui permet de repérer un
mot-clé trop large ou inutile.

### Radicaux plutôt que formes complètes

Un mot-clé est cherché comme **sous-chaîne**, donc un **pluriel ne trouve pas
le singulier** : `réseaux` rate « Technicien réseau ». La liste par défaut
utilise donc le radical le plus court, ce qui attrape toutes les formes
dérivées d'un coup.

Corollaire : n'ajoutez pas une forme longue si son radical est déjà dans la
liste. `apprentissage` n'apporterait rien à côté de `apprenti`, qui le contient
déjà — il ne ferait que dupliquer la ligne dans *Répartition par mot-clé* et
afficher deux fois la même information dans la colonne *Mots-clés*.

### Acronymes : la règle des majuscules

Un mot-clé écrit **tout en majuscules** est traité comme un acronyme et cherché
comme **mot entier**. Idem pour tout mot-clé de 2 caractères ou moins.

C'est indispensable pour `IT` : en sous-chaîne, les lettres « it » se trouvent
dans *sécurité*, *qualité*, *activité*, *petit*, *site*... et retiendraient à
peu près n'importe quelle offre. Avec la règle du mot entier, `IT` retient
« Technicien IT » et « Support IT/Réseau », mais ignore « Responsable qualité ».

Pour chercher un acronyme en sous-chaîne malgré tout, écrivez-le en minuscules
(`"it"` reste un mot entier car trop court, mais `"sql"` en minuscules
correspondra aussi à *MySQL*).

## Récupérer ses offres depuis Indeed et HelloWork

**À savoir d'emblée** : ni Indeed ni HelloWork ne proposent de bouton
« exporter en CSV » pour les candidats. Il n'existe pas de flux RSS
utilisable non plus (celui d'Indeed a été retiré). Le CSV se construit donc
à la main, ou en semi-automatique depuis le navigateur.

### Méthode A — tableur (fiable, recommandée)

Comptez 20 à 30 minutes pour une trentaine d'offres. C'est la seule méthode
qui ne casse pas quand les sites changent leur interface.

1. **Créez le tableur.** Google Sheets, Excel ou LibreOffice Calc. En ligne 1,
   les cinq en-têtes exactement : `titre`, `entreprise`, `ville`, `lien`, `date`.

2. **Passez la colonne `date` en Texte** *avant* de saisir quoi que ce soit —
   sinon le tableur reformate les dates à sa façon. Dans Excel :
   sélectionnez la colonne, `Accueil > Format de nombre > Texte`.

3. **Ouvrez votre liste d'offres sauvegardées.**
   - Indeed : `https://myjobs.indeed.com` (rubrique « Mes emplois »).
   - HelloWork : votre espace candidat, rubrique des offres sauvegardées.

4. **Pour chaque offre, remplissez une ligne.** Le plus rapide : ouvrez
   l'offre dans un nouvel onglet (clic du milieu), puis `Ctrl+L` `Ctrl+C`
   pour copier l'URL depuis la barre d'adresse, et `Ctrl+W` pour fermer.

5. **Pour la colonne `date`, recopiez la mention affichée telle quelle.**
   Indeed et HelloWork écrivent « il y a 3 jours » plutôt qu'une date : pas
   besoin de convertir, le script le fait (voir *Dates relatives* plus haut).
   Une date absolue au format `AAAA-MM-JJ` reste évidemment acceptée, et
   demeure plus précise si vous l'avez.

   Un point à garder en tête : une mention relative est calculée **au moment où
   vous lancez le script**. Si vous notez « il y a 3 jours » aujourd'hui et que
   vous relancez la commande la semaine prochaine, l'offre sera datée de 3 jours
   avant *cette* exécution. Pour figer la date, remplacez la mention par la date
   absolue que le rapport a calculée.

6. **Exportez en CSV.**
   - Google Sheets : `Fichier > Télécharger > Valeurs séparées par des virgules (.csv)`.
     C'est l'option la plus sûre — toujours de l'UTF-8 propre.
   - Excel : `Fichier > Enregistrer sous > CSV UTF-8 (délimité par des virgules)`.
   - LibreOffice : `Fichier > Enregistrer sous > Texte CSV`, cochez
     `Éditer les paramètres du filtre`, jeu de caractères `Unicode (UTF-8)`.

   Peu importe si votre Excel écrit des points-virgules au lieu de virgules :
   le script détecte le délimiteur et l'encodage tout seul.

7. **Lancez le script.**

   ```bash
   python filtre_offres.py mes_offres.csv
   ```

   S'il signale des anomalies, ouvrez la section *Anomalies* du rapport : elle
   donne le numéro de ligne exact à corriger dans le tableur.

### Méthode B — extraction depuis la console du navigateur (rapide, fragile)

Plus rapide, mais dépend de la structure HTML du site : elle casse dès qu'ils
la modifient, et les colonnes `entreprise` et `ville` sont devinées à partir de
l'ordre du texte dans la carte de l'offre — **relisez toujours le résultat**.
Notez aussi que les conditions d'utilisation d'Indeed interdisent l'extraction
automatisée de données ; à vous de juger pour un usage personnel sur vos
propres offres sauvegardées.

1. Ouvrez votre page d'offres sauvegardées et **faites défiler jusqu'en bas**
   pour que toutes les offres soient chargées.
2. Ouvrez la console : `F12`, onglet *Console*.
3. Vérifiez d'abord le motif d'URL : ouvrez une offre et regardez son adresse.
   Adaptez la variable `MOTIF` ci-dessous si nécessaire.
4. Collez ce code, `Entrée`. Le CSV est affiché **et copié dans le
   presse-papiers** ; collez-le dans votre tableur.

```javascript
(() => {
  const MOTIF = /viewjob\?jk=|\/rc\/clk|\/offre-emploi|\/emplois\//;
  const vus = new Set();
  const lignes = [["titre", "entreprise", "ville", "lien", "date"]];
  const aujourdhui = new Date().toISOString().slice(0, 10);

  document.querySelectorAll("a[href]").forEach((a) => {
    let href;
    try {
      href = new URL(a.getAttribute("href"), location.origin).href;
    } catch (e) {
      return; // href inexploitable : on ignore ce lien
    }
    if (!MOTIF.test(href) || vus.has(href)) return;
    const titre = (a.innerText || "").trim().split("\n")[0];
    if (!titre) return;
    vus.add(href);

    // Remonte jusqu'à la carte de l'offre : on s'arrête juste avant que le
    // conteneur n'englobe une deuxième offre (sinon on ramasse toute la page).
    const estLienOffre = (x) => {
      try {
        return MOTIF.test(new URL(x.getAttribute("href"), location.origin).href);
      } catch (e) {
        return false;
      }
    };
    let carte = a;
    while (carte.parentElement) {
      const parent = carte.parentElement;
      if ([...parent.querySelectorAll("a[href]")].filter(estLienOffre).length > 1) break;
      carte = parent;
    }

    // Textes des noeuds feuilles de la carte, hors titre : entreprise et ville
    // en tête dans la grande majorité des cas.
    const bouts = [...new Set(
      [...carte.querySelectorAll("*")]
        .filter((el) => !el.children.length && el !== a && !a.contains(el))
        .map((el) => (el.textContent || "").trim())
        .filter(Boolean)
    )];
    lignes.push([titre, bouts[0] || "", bouts[1] || "", href, aujourdhui]);
  });

  const csv = lignes
    .map((l) => l.map((c) => '"' + String(c).replace(/"/g, '""') + '"').join(";"))
    .join("\n");
  console.log(csv);
  if (typeof copy === "function") copy(csv);
  return lignes.length - 1 + " offre(s) extraite(s)";
})();
```

5. Dans le tableur, vérifiez `entreprise` et `ville` — c'est là que les erreurs
   se concentrent — puis exportez en CSV comme à l'étape 6 de la méthode A.

### Entretenir le fichier dans le temps

Gardez **un seul** CSV cumulatif et ajoutez les nouvelles offres en bas : le
script trie par date, l'ordre de saisie n'a donc aucune importance. Pour
repérer les doublons, triez le tableur sur la colonne `lien`.

## Le rapport généré

Le fichier Markdown contient :

1. **En-tête** — source, date de génération, mots-clés utilisés, nombre
   d'offres retenues sur le total lu, sens du tri.
2. **Tableau des offres** — trié par date, titre cliquable vers l'annonce.
3. **Répartition par mot-clé** — nombre d'offres par mot-clé.
4. **Anomalies** — liste des problèmes rencontrés, avec le numéro de ligne.

Les offres sans date exploitable apparaissent toujours en fin de tableau,
jamais mélangées aux offres datées.

## Gestion des erreurs

Deux niveaux de traitement.

**Erreur fatale** — le fichier entier est inexploitable : message sur
`stderr`, code de sortie `2`, aucun fichier écrit.

- fichier introuvable, ou chemin qui n'est pas un fichier
- fichier vide
- pas de ligne d'en-tête
- colonne obligatoire manquante (le message indique laquelle, et ce qui a été trouvé)
- encodage illisible
- liste de mots-clés vide

**Anomalie non bloquante** — la ligne fautive est ignorée ou dégradée, le
traitement continue, et le problème est consigné dans la section *Anomalies*
du rapport :

| Cas | Traitement |
|-----|------------|
| Titre absent | ligne ignorée |
| Date absente, ou illisible même en relatif | offre gardée, classée en fin de liste, date affichée `_n/a_` |
| Lien non `http(s)` (ex. `javascript:`) | lien retiré, titre affiché sans lien |
| Champs surnuméraires sur la ligne | champs en trop ignorés |
| Champs manquants sur la ligne | traités comme vides |
| Ligne entièrement vide | ignorée silencieusement |

Codes de sortie : `0` succès · `1` anomalies avec `--strict` · `2` erreur fatale.

Le contenu texte est échappé avant écriture : les caractères `|`, `[`, `]`,
`*`, `_` et les backticks d'un titre ne peuvent pas casser le tableau
Markdown, et seules les URL `http(s)` deviennent des liens.

Les messages console sont en ASCII et les flux de sortie tolèrent les
caractères non encodables : sur une console Windows ancienne (cp437, cp850),
l'affichage ne fait plus échouer le script. Le rapport Markdown, lui, est
toujours écrit en UTF-8 avec les accents intacts.

## Fichiers

| Fichier | Rôle |
|---------|------|
| `filtre_offres.py` | le script |
| `exemple_offres.csv` | jeu d'essai, contenant volontairement des lignes fautives |
| `README.md` | ce fichier |

Le CSV d'exemple couvre chaque cas d'anomalie du tableau ci-dessus : lancez-le
pour voir la section *Anomalies* se remplir.
