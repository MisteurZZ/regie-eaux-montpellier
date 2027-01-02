# Régie des eaux Montpellier

Intégration personnalisée pour le portail abonnés de la Régie des eaux de Montpellier Méditerranée Métropole. Elle récupère les relevés du compteur d’eau et importe les volumes à leur date de mesure dans le tableau de bord Énergie. Elle est configurée depuis l’interface de Home Assistant et s’exécute sur Home Assistant OS sans navigateur.

**Version 0.3.2** · La relève reste programmée à 05 h 15 en heure de Paris. Les options de contrat sont désactivées par défaut. La mise à jour conserve les identifiants des entités et les statistiques Énergie.

## Connexion avec un code reçu par e-mail

1. Après la mise à jour, redémarrez Home Assistant et conservez le contrat existant. Lors de la première connexion, la Régie peut envoyer un code.
2. Ouvrez la demande de réauthentification dans **Paramètres → Appareils et services → Régie des eaux Montpellier**. Saisissez le dernier code reçu dans les cinq minutes. S’il a expiré, demandez un nouveau code depuis le formulaire.
3. Vérifiez que **Connexion au portail** indique **Connecté** et que **Dernière synchronisation réussie** avance. La date de mesure peut rester identique si la Régie n’a pas encore publié de nouveau relevé.

Les lectures sont automatiques tant que la Régie accepte la session. Si elle expire avant le prochain relevé quotidien, vous devrez valider une nouvelle connexion. Une session de deux heures ne couvre pas deux relevés espacés de 24 heures. La durée dépend du portail.

Dès que l’intégration détecte cette double authentification, elle suspend les tentatives de connexion en attente de validation. Un redémarrage complet perd la session et nécessite alors une validation manuelle. Ouvrir la demande de réauthentification ou appuyer sur **Actualiser les relevés** pendant l’attente ne demande aucun nouvel e-mail. Validez le formulaire de demande de code quand vous avez accès à votre messagerie.

La demande de correction liée au code propose trois actions : **Reconnecter maintenant**, **Reporter de 24 h** et **Ignorer jusqu’à la reconnexion manuelle**. Le report ou l’ignorance masque la correction, conserve les relevés locaux et suspend les échanges avec le portail. Le choix persiste après un redémarrage. Après 24 h, la correction revient sans nouvel e-mail. Pour la rouvrir avant, utilisez le bouton **Reconnecter le compteur** de l’appareil, puis ouvrez la correction et choisissez de demander un code. Les données ne sont pas actualisées tant que la connexion n’est pas validée ; les indicateurs de connexion et d’ancienneté restent actifs. Les erreurs d’identifiants hors double authentification restent signalées normalement.

## Suivi du contrat

Dans **Configurer**, trois options indépendantes activent les lectures du contrat. Le compteur fonctionne sans elles.

- **Facturation** ajoute le solde signé, le montant TTC et la date de la dernière facture, le montant et la date du dernier paiement et le mois prévisionnel de facturation. Un capteur supplémentaire apparaît uniquement si la Régie communique explicitement le reste dû sur la facture, y compris un zéro. Un solde positif correspond à un crédit et un solde négatif à une somme exigible. Ne pas additionner le solde et le dernier paiement.
- **Prélèvements** ajoute la date et le montant TTC de la prochaine échéance prévue. Le jour du prélèvement reste inclus tant que son exécution n’est pas confirmée. La date change localement à minuit en heure de Paris. Une échéance prévue ne prouve pas qu’un règlement a eu lieu.
- **Informations de consommation de la Régie** ajoute la moyenne officielle en litres par jour et sa période, le seuil et l’état du service d’alerte ainsi que la nature du dernier relevé. Ces valeurs sont indépendantes des moyennes et alertes locales. Un service actif indique une souscription, même si la consommation reste sous le seuil. La consultation ne modifie aucun réglage sur le portail.

La nature du relevé est lue dans le graphique journalier. Le rapprochement exige le même jour à Paris et le même index. Si plusieurs lignes correspondent, seule une correspondance horaire exacte et unique permet de les départager. Une valeur absente ou ambiguë reste inconnue.

Les lectures réutilisent la session du compteur. Compter quatre demandes par cycle quotidien pour la facturation et une par semaine pour l’échéancier, avec renouvellement après la dernière date connue. Les informations complémentaires utilisent trois lectures par cycle quotidien. Le graphique est relu si le dernier index ou son horodatage change. Une première activation peut déclencher ces lectures immédiatement. Les actualisations du compteur dans le même cycle réutilisent les autres lectures réussies. Une erreur peut rendre la valeur inconnue. Vérifiez la date de dernière réussite dans l’attribut `last_success` si le portail est indisponible.

Home Assistant conserve les données financières dans son historique et un cache privé local. La désactivation efface la partie correspondante du cache et rend indisponibles les entités déjà créées. Elle ne supprime pas l’historique de Recorder. Les réponses complètes ne sont pas enregistrées. Les montants ne sont pas importés dans Énergie.

### Vérification facultative sur ordinateur

Depuis la racine du dépôt, lancez `python3 -m tools.check_billing` pour le contrat ou `python3 -m tools.check_water` pour les informations de consommation dans un terminal privé. Entrez les identifiants et le numéro de contrat dans les invites masquées. Le script affiche uniquement la disponibilité des champs ou des indications de format. Il ne valide pas les montants par comparaison avec une facture.

## Installation manuelle sur Home Assistant Green

1. Décompressez l’archive sur votre ordinateur. À l’aide de votre accès habituel à la configuration de Home Assistant, copiez le dossier `custom_components/regie_eaux_montpellier` dans le dossier `custom_components` de Home Assistant. Créez ce dernier s’il manque. Le fichier manifeste doit se trouver dans `/config/custom_components/regie_eaux_montpellier/manifest.json`.
2. Redémarrez Home Assistant.
3. Ouvrez **Paramètres → Appareils et services → Ajouter une intégration**, puis cherchez **Régie des eaux Montpellier**.
4. Saisissez votre identifiant, votre mot de passe et le numéro de contrat imprimé sur votre facture. Conservez les zéros initiaux. L’intégration valide l’ouverture de session et l’accès aux relevés avant de créer l’appareil.
5. Si vous avez plusieurs contrats, répétez l’ajout avec chaque numéro. Chaque contrat a son propre appareil, ses réglages et sa source Énergie. La saisie du numéro est manuelle.

## Installation depuis le Marketplace ou HACS

Le dépôt de l’intégration est [MisteurZZ/regie-eaux-montpellier](https://github.com/MisteurZZ/regie-eaux-montpellier).

- **Mise à jour** — Ouvrez la fiche de l’intégration dans le Marketplace ou HACS. Installez la mise à jour et redémarrez Home Assistant si demandé. Conservez le contrat configuré et les sources Énergie existantes.
- **Première installation** — Ajoutez le dépôt à partir de son lien dans le Marketplace ou comme dépôt personnalisé de type Intégration dans HACS. Une fois l’installation terminée, ajoutez le contrat dans **Paramètres → Appareils et services**.

## Entités

| Entité | Valeur |
| --- | --- |
| Index du compteur | Index cumulatif affiché à trois décimales en m³. L’index de l’API est en litres. |
| Consommation du dernier relevé | Volume publié pour l’intervalle qui se termine à la date du dernier relevé, en L. Si le volume manque, le capteur est inconnu. |
| Date du dernier relevé | Date et heure réelles du dernier index. |
| Moyenne quotidienne | Volume total sur les intervalles vérifiables divisé par leur durée cumulée en jours de 24 h. |
| Durée du dernier intervalle | Heures réellement écoulées entre les deux derniers index. |
| Dernier intervalle ramené à 24 h | Volume en litres extrapolé sur 24 h au rythme du dernier intervalle. |
| Moyennes quotidiennes estimées sur 7 et 30 jours | Litres par 24 h sur les 168 ou 720 heures précédant la dernière mesure. Une fenêtre incomplète donne un état inconnu. |
| Dernière synchronisation réussie | Date du dernier échange réussi avec le portail depuis le chargement, même si les relevés restent identiques. |
| Relevé de plus de 72 h | Capteur binaire actualisé chaque heure et à la synchronisation, y compris si le portail ne répond plus après le démarrage. Inconnu en l’absence de premier relevé. |
| Consommation du mois précédent | Volume publié en m³, avec l’attribut `partial` si la période n’est pas intégralement couverte. |
| Évolution mensuelle à durée égale (estimation) | Variation en pourcentage du volume depuis le début du mois par rapport à la même durée du mois précédent. L’attribut `compared_hours` indique la durée utilisée. |
| Coût variable estimé du mois et de l’année | Deux capteurs en euros pour les seuls relevés couverts par un tarif actif. Inconnus si la fonction est désactivée ou si aucun volume n’est valorisé. |
| Consommation du mois | Somme des volumes publiés pour le mois courant à Paris, en m³. |
| Consommation de l’année | Somme des volumes publiés pour l’année courante à Paris, en m³. |
| Connexion au portail | Résultat de la dernière synchronisation, heure du dernier relevé et âge. L’attribut `reading_stale` passe à vrai au-delà de 72 h. |
| Consommation élevée | Passe à « détecté » si la consommation du dernier intervalle dépasse le seuil défini dans les options de l’intégration. Par défaut, le seuil à 0 désactive l’alerte. |
| Reconnecter le compteur | Rouvre la correction quand une connexion est requise, sans demander de code automatiquement. |
| Actualiser les relevés | Bouton de synchronisation manuelle soumis au même délai de reprise et à un intervalle minimal de 60 s. |

### Choisir le mode de l’alerte

Dans **Configurer**, le seuil est exprimé par relevé comme en 0.1.7. Pour tenir compte de la durée entre les deux derniers index, cocher **Comparer le dernier intervalle sur une base de 24 h**. Par exemple, 900 L en 36 h représentent 600 L par 24 h. À 800 L, seul le mode par relevé déclenche l’alerte. Un seuil de zéro désactive les deux modes. Le réglage reste local et ne modifie aucun service de la Régie. Une alerte de Home Assistant peut déclencher une automatisation. Le retard de publication ne permet pas une détection instantanée des fuites.

### Interpréter les comparaisons

La durée des intervalles est calculée en UTC. Les limites des mois suivent l’heure de Paris. La comparaison part du premier jour de chaque mois à minuit et s’arrête à la durée commune disponible au dernier relevé. Les intervalles à cheval sur une limite sont répartis au prorata, uniquement pour les estimations. Une référence nulle, incomplète ou incohérente donne un état inconnu. La moyenne générale exclut les volumes absents, les durées inconnues et les écarts d’index incohérents. Les volumes nuls restent inclus.

L’attribut `inconsistent_intervals` de la connexion indique le nombre d’intervalles incohérents en cache. L’intégration refuse un lot qui introduit deux index consécutifs identiques associés au même volume positif. Elle conserve le cache antérieur. Un doublon déjà présent dans ce cache reste signalé et ne bloque pas la réception de relevés ultérieurs. Cette protection ne détecte pas toutes les corrections possibles.

Pour une mise à niveau manuelle, conserver une sauvegarde et le dossier de la version précédente. Remplacer le dossier de l’intégration sans supprimer son entrée ni les sources Énergie puis redémarrer. Le retour en 0.1.7 utilise le même format de cache. Vérifier les automatisations fondées sur la moyenne quotidienne.

## Tableau de bord Énergie

1. Attendez la réussite de la première synchronisation avec au moins un relevé portant un volume.
2. Dans **Outils de développement → Statistiques**, recherchez **Régie des eaux Montpellier · Eau**. Le suffixe permet de distinguer les contrats. L’identifiant de la source est également affiché dans les attributs de **Connexion au portail**.
3. Ouvrez **Paramètres → Tableaux de bord → Énergie**. Dans **Source d’eau → Ajouter une consommation**, choisissez cette statistique externe. Utilisez une seule source par compteur physique. Le capteur **Index du compteur** sert à vérifier le relevé affiché et sa configuration ne génère pas une seconde statistique de consommation.
4. Affichez une période couverte par le portail. Le jour de mesure s’affiche correctement lorsque le fuseau horaire de Home Assistant est réglé sur **Europe/Paris**.

Le Recorder reçoit des cumuls absolus en m³, indexés par heure de mesure en UTC. Un point de référence au début de l’heure précédente permet à Home Assistant de calculer la différence du premier volume. Ce point porte uniquement le cumul déjà connu. L’heure de mesure sert à dater le volume total de l’intervalle. Les volumes sont regroupés par date locale pour les capteurs mensuels et annuels. Les deux occurrences d’une même heure lors du passage à l’heure d’hiver restent distinctes.

Les relevés reçus tardivement reviennent à leur date de mesure. Les nouveaux volumes et les corrections explicites à un horodatage existant recalculent les cumuls affectés. Une nouvelle importation remplace les points existants à ces heures, ce qui évite les doublons. L’historique est conservé dans le stockage interne de l’intégration à travers les redémarrages et les réponses incomplètes. Un jour manquant reste sans relevé et sans estimation. Si une ligne déjà connue perd son champ volume dans une réponse suivante, le dernier volume publié est conservé. Une correction qui change l’horodatage d’une ligne exige un identifiant de relevé stable ou une règle de remplacement à vérifier auprès du portail.

### Coût estimé de l’eau

1. Dans **Paramètres → Appareils et services → Régie des eaux Montpellier → Configurer**, activez **Coût estimé** pour votre contrat. Le tarif proposé est **3,6078 €/m³ TTC**. Choisissez la date de départ de l’estimation. Par défaut, le formulaire propose la date du plus ancien relevé qui comporte un volume.
2. Dans la configuration du tableau de bord **Énergie**, ouvrez votre source d’eau existante puis sélectionnez **Utiliser une entité de suivi des coûts totaux**. Choisissez **Régie des eaux Montpellier · Coût estimé**, avec le même suffixe que votre source d’eau. La source de coût apparaît dès qu’un relevé porte un volume à partir de la date de départ choisie.
3. Pour modifier le prix, saisissez le nouveau tarif et sa date d’entrée en vigueur dans les options. Choisissez une date future, au plus tôt le lendemain en heure de Paris. Un relevé publié en retard est valorisé au tarif de sa date de mesure. Une correction de volume recalcule les cumuls au tarif applicable à cette même date.

Le prix proposé de 3,6078 €/m³ est indicatif. Utiliser un tarif variable adapté au contrat. Le calcul exclut les frais fixes et ne modélise pas les tranches. Si la date d’effet du premier tarif ou le début de l’historique tombe en cours d’année, le montant de l’année est partiel.

La désactivation suspend les nouveaux imports de coûts. Les statistiques déjà enregistrées et les tarifs sont conservés. Retirez la source de coût du tableau de bord si vous souhaitez masquer les montants. La réactivation reprend l’historique disponible avec les dates et tarifs enregistrés.

### Exemple de calcul

Une consommation de 300 L en 12 h suivie de 600 L en 36 h représente 900 L en 48 h. La moyenne est donc de 450 L par 24 h. Avec un tarif constant de 4 €/m³, le coût estimé de ces volumes est de 3,60 €.

## Synchronisation et dépannage

- **Données anciennes avec connexion active**. Comparez la date du dernier relevé au portail. L’intégration relit la liste disponible à chaque synchronisation et permet ainsi de récupérer les journées publiées en retard.
- **Connexion inactive**. Les capteurs gardent les dernières valeurs connues. Après la première synchronisation, un échec temporaire décale les essais de 15, 30, 60 puis 120 minutes. Le portail peut demander un délai plus long avec `Retry-After`. En régime normal, la synchronisation a lieu au démarrage puis chaque jour à 05 h 15 en heure de Paris, avec prise en compte des changements d’heure.
- **Session expirée**. Pour les comptes sans double authentification, un refus HTTP 401, 403 ou 410 pendant la lecture déclenche une reconnexion et une seule reprise de la requête. Si la connexion elle-même refuse les identifiants, Home Assistant ouvre le parcours de réauthentification. Le journal indique les codes HTTP successifs si le portail rejette aussi la session renouvelée.
- **Réponse inattendue**. Vérifiez d’abord que vous pouvez vous connecter au portail. Dans **Paramètres → Système → Journaux**, recherchez `Portal login validation failed` ou `Portal readings validation failed` pour distinguer l’étape en cause. En cas de refus HTTP, le journal identifie la page de connexion, le script public, le jeton anonyme ou la requête de connexion. Consultez ensuite la liste de validation ci-dessous. Le client vérifie le format des mesures et signale une réponse paginée partielle plutôt que d’importer un historique tronqué à son insu.
- **Diagnostic**. Le fichier téléchargeable depuis l’intégration indique uniquement la réussite de la synchronisation et la présence de relevés et de volumes. Home Assistant stocke le mot de passe dans son entrée de configuration. Les cookies et jetons restent en mémoire. Seuls un indicateur de double authentification et une empreinte de l’identifiant sont ajoutés au stockage privé local. Le code à usage unique n’est pas enregistré.

## Validation sur un contrat réel avant mise en production

Le client lit les paramètres de l’application publiés dans `/app/app.js` sur le portail. Il les utilise pour obtenir un jeton temporaire auprès de `/webapi/Acces/generateToken`, puis transmet ce jeton au POST `/webapi/Utilisateur/authentification`. La réponse de connexion renvoie le jeton de session dans `tokenAuthentique`. L’intégration conserve les paramètres publics, jetons et cookies en mémoire. En cas de double authentification, le premier jeton sert uniquement à valider le code via le portail. L’intégration vérifie ensuite l’accès aux relevés avec la session validée.

1. Vérifiez que Home Assistant charge les relevés de votre contrat après la saisie des identifiants. Si le formulaire affiche une erreur, relevez uniquement le message affiché et les lignes de journal commençant par `Portal login validation failed` ou `Portal readings validation failed`.
2. Comparez le dernier index et le dernier volume à l’agence en ligne, puis vérifiez le bouton d’actualisation. Après expiration, vérifiez que le compte se reconnecte ou que Home Assistant demande une validation.
3. Dans Énergie, comparez plusieurs dates disponibles. Relancez une synchronisation et redémarrez Home Assistant. Vérifiez que la source reste la même, que les jours gardent leur consommation et que le cumul reste exact.
4. Si le coût estimé est activé, comparez le montant affiché dans Énergie au volume couvert multiplié par le tarif en vigueur aux dates de mesure. Choisissez une période couverte par un seul tarif pour le premier contrôle.
5. Sur un contrat plus ancien, vérifiez le nombre de résultats et la profondeur de l’historique. Si `nbTotalResultats` dépasse le nombre de lignes retournées, identifiez les paramètres de pagination utilisés par le portail. Vérifiez aussi le traitement des corrections et des intervalles couvrant plusieurs jours.

## Développement et licence

Les tests du client, de l’historique et des tarifs s’exécutent sans dépendance Home Assistant et sans identifiants.

```sh
python3 -m unittest discover -s tests -p 'test_*.py'
```

Pour vérifier la double authentification, lancez `python3 -m tools.check_session` dans un terminal privé depuis la racine du dépôt. Le test ouvre une session et effectue deux lectures avec les mêmes cookies. Ne communiquez jamais le code reçu.

Pour tester la connexion sans code depuis un Mac sans réinstaller Home Assistant, lancez `python3 -m tools.check_portal` depuis la racine du dépôt avec Python 3.9 ou ultérieur. Le terminal masque la saisie des identifiants et du contrat. Le résultat affiche le nombre de relevés ou le détail non sensible de l’erreur. Ce contrôle utilise le même client et le transport HTTPS de Python.

Pour exécuter aussi les tests du Config Flow, des entités et du Recorder, utilisez un environnement de test isolé avec Python 3.14.2 ou ultérieur.

```sh
python3.14 -m venv .venv
. .venv/bin/activate
python -m pip install 'homeassistant==2026.12.4' 'pytest-homeassistant==2026.12.4' 'habluetooth==7.2.1'
python -m pytest -q
```

Les tests GitHub utilisent un portail simulé. Pour reproduire la seconde configuration dans un environnement séparé, installer `homeassistant==2026.11.2`, `pytest-homeassistant==2026.11.2` et `habluetooth==7.1.3`. Ces dépendances sont réservées aux tests.

Le projet est sous licence MIT. Le dépôt [Eaux de Marseille](https://github.com/EnO33/eaux-marseille-ha), d’EnO33 et de ses contributeurs, a servi de référence fonctionnelle. La [note d’analyse](ANALYSE.md) décrit les éléments consultés, les adaptations et les inconnues.
