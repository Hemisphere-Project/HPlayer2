# Lecteur HPlayer2 (RastaOS 7.5) — fiche opérateur

> **v6, 23/12/2026** — pour l'image qui suit la 7.5.1 : numéro fixe du lecteur (Pi-tools
> `/boot/id`), bouton **Reset Player** (hplayer2#t-120, Pi-tools `player-reset`), turbo désactivé.
> **v5, 17/12/2026** — v5 (2e relecture de Thomas) : une seule page web, la configuration s'ouvre
> par **Settings** ; voyants ; réglages notés **cadre › réglage** = valeur ; cadence automatique
> (`auto-refresh` actif par défaut) ; ligne https mise à jour (le lecteur répond aussi en https,
> certificat maison). Ces deux derniers points : HPlayer2 tag `rastaos-7.5.1` (`3225f82` +
> `330116c`), fusionné dans master le 17/12 (`95adf94`). v4 : suppression des médias
> depuis la page, plus d'options `/boot`. Sources : HPlayer2 `rastaos-7.5.1` (profil `biennale`,
> `core/interfaces/http2`, `core/engine/hdmi.py`), Pi-tools `2026` (webconf NAME, SYNC).
> Ce cartouche disparaît du PDF.

## 1. Brancher

- **Écran** : câble HDMI. **Son** : sortie jack (toujours active), HDMI, ou carte son USB (elle
  peut se brancher lecteur allumé). **Câble réseau** : facultatif. **Clé USB** : facultative, ses
  médias sont lus avec ceux de la carte.
- Brancher l'alimentation : le lecteur démarre seul et **lit ses médias en boucle** (aucun
  bouton). Écran allumé avant ou après : peu importe, le lecteur le détecte. Couper le courant le
  soir : sans risque.
- **Voyants** : **rouge** fixe = alimentation correcte, éteint ou clignotant = alimentation trop
  faible (changer le bloc ou le câble) ; **vert** qui clignote = lecture de la carte SD, jamais
  allumé = carte absente ou illisible.

## 2. Se connecter

![http://10.0.0.1/](qr:http://10.0.0.1/)

- Chaque lecteur diffuse **son propre réseau Wi-Fi**, qui porte son nom (`player-NNN`, 5 GHz). Le
  mot de passe est communiqué à part : il ne figure pas sur cette fiche.
- **NNN = son numéro** (étiquette), fixe : renommé `Lacroix3`, il devient `Lacroix3-012`.
- Une fois connecté à ce Wi-Fi, **scanner le QR code** : il ouvre la page du lecteur,
  `http://10.0.0.1`. Le bouton **Settings**, en bas de la page, ouvre la configuration.
- Par câble réseau : la même page, à l'adresse que le routeur a attribuée au lecteur.

## 3. Gérer les médias

- Cadre **Files**. **Ajouter** : badge bleu **upload**, à droite du nom du dossier. Sur chaque
  fichier : **corbeille** rouge = supprimer, **crayon** jaune = renommer, **flèche** verte =
  télécharger ; **DMX** = conduite lumière.
- **Tous les médias présents sont lus, en boucle**, sous-dossiers compris, **par ordre
  alphabétique** : pour fixer l'ordre, nommer les fichiers `01_…`, `02_…`. Dossiers cachés et
  corbeille Windows ignorés. Ajouter, supprimer ou renommer un média relance la boucle au début.
- `0_mire.mp4` (image de test) ne passe que s'il n'y a **aucun autre média** : on peut la laisser.
- **Format conseillé** : MP4 en **H.264**, **1080p au maximum** (au-delà, la lecture décroche),
  environ 10 Mb/s. Turbo désactivé.

## 4. Réglages

Sur la page du lecteur (**cadre** › **réglage** = valeurs) :

- **Volume** : le curseur sous la barre de lecture.
- **Display**
  - **auto-refresh** = `on — switch, then replay` (défaut) : l'écran suit la vidéo (§5) · `off` : mode fixe.
- **Schedule** (planning) : il a besoin de l'**horloge RTC**, sans elle le lecteur joue en permanence.
  - **restrict playback to a daily window** = coché : planning actif (décoché par défaut).
  - **open / close** = heures · **days** = jours · **volume** = volume de chaque jour.
  - **clean slate** = coché : redémarrage 10 min avant l'ouverture et 5 min après la fermeture.
- **Sync options** (lecteur seul, ou maître d'un groupe)
  - **loop gap** = secondes de noir et de silence avant que la boucle reprenne · `0` (défaut) : sans pause.
  - **volume link** = `off` : chacun son volume · `absolute` : celui du maître ·
    `relative` : le maître décale chacun.

Dans **Settings** (un changement s'applique à **Save**) :

- **NAME**
  - **Name** = nom du lecteur et de son Wi-Fi, numéro ajouté (effet au redémarrage).
- **SYNC** (à Save, le lecteur redémarre dans son nouveau rôle)
  - **SYNC mode** = `disable` : seul · `slave` : esclave · `master` : maître. **Un seul maître par groupe.**
  - **SYNC interface** = `eth0` (câble réseau) · `wlan0` (clé Wi-Fi USB).
  - **SYNC channel** = un numéro, le même pour tout le groupe.

- **Reset Player** (bas de la page) = **remis à neuf**, sans retour : médias (sauf la mire), réglages,
  synchro et nom effacés. Il demande le **numéro du lecteur**. Pas de bouton : image 7.5.1 ou avant.

## 5. Conseils

- **Cadence** : le lecteur cale seul l'écran sur la cadence de la vidéo (25 ou 50 i/s → 50 Hz,
  30 ou 60 i/s → 60 Hz, 24 i/s → 24 Hz si l'écran le propose), au prix de 1 à 2 s de noir au
  lancement. Une boucle qui mélange les cadences refait ce noir à chaque changement : garder une
  seule cadence par lecteur, ou passer **Display › auto-refresh** sur `off`.

## 6. Dépannage

| Problème | Que faire |
|---|---|
| Écran noir ou « mode non pris en charge » | Éteindre puis rallumer l'écran : le lecteur le redétecte en une minute environ. Sinon, couper puis remettre le courant du lecteur. |
| 1 à 2 s de noir au départ | Normal : l'écran passe à la cadence de la vidéo (§5). |
| Écran noir, page accessible | Le lecteur a-t-il des médias ? Est-on hors des heures du planning ? L'horloge (RTC) est-elle à l'heure ? |
| La mire passe à la place du film | Le lecteur ne voit pas le film : est-il dans un dossier caché ? La clé USB est-elle branchée ? |
| Avertissement de sécurité, adresse en `https://` | Le lecteur répond aussi en https (certificat maison) : « Paramètres avancés » puis « Continuer vers le site », ou taper `http://10.0.0.1`. En https, **Settings** donne un lien. |
| Pas de son | Le jack sort toujours le son ; les badges Jack, HDMI, USB en haut de page montrent les sorties actives. HDMI muet : coupé par le technicien ? Carte son USB : la rebrancher. |
| Un esclave n'est pas synchronisé | Même canal que le maître ? Un seul maître ? Clé Wi-Fi USB en place ? Sans maître ni clé, il joue seul. |
| Rien ne marche | **Reset Player** (§4), sinon faire reflasher la carte avec l'image de référence. |
