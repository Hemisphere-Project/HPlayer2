# Lecteur HPlayer2 (RastaOS 7.5) — documentation technique

> **v6, 23/12/2026** — pour l'image qui suit la 7.5.1 : numéro fixe `/boot/id` (Pi-tools
> `hostrename/README.md`), **Reset Player** (hplayer2#t-120) et sa commande `player-reset`, turbo
> **désactivé** (`rastaos-roles/stamp --turbo off`).
> **v5, 17/12/2026** — relecture de Thomas : termes techniques gardés en anglais plutôt que mal
> traduits ; hiérarchie « l'essentiel » (§1-8) / annexe (détails, commandes ssh) ; RTC et turbo
> **actifs** sur l'image (lu dans `config.txt` de `RastaOS-7.5.1-Biennale26.img`, partition boot) ;
> plus de mode fichier pour la flightbox (toute la flotte reflashée le 17/12) ; synchro :
> `/boot/hplayer2.conf` l'emporte sur Settings › SYNC, `wall` actif par défaut ; libellés de la
> page ; le watcher HDMI garde le mode d'auto-refresh (`fb91477`). 2e lecture : les deux modes de
> synchro côte à côte, Wi-Fi (clé + Settings › SYNC, variante câble) et Nowde (rôle porté par le
> module, cadre Nowde de la page : `core/interfaces/http2/full.html`, `core/interfaces/nowde.py`,
> Nowde `README.md` § Roles) ; `radar-filter` retiré (boîtier hors production seulement).
> Sources : HPlayer2 tag `rastaos-7.5.1` (`fb91477`, fusionné dans master le 17/12, `95adf94`) ;
> Pi-tools tag `rastaos-7.5.1` (README des modules, `image/`, webconf) ; l'image
> `RastaOS-7.5.1-Biennale26.img` (`config.txt`, `starter.txt`, `hplayer2.conf`, `VERSION`) ;
> Runbooks `rastaos-roles`. Ce cartouche disparaît du PDF.

Les §1 à 8 suffisent pour une installation ; l'annexe donne le détail et les commandes ssh.

## En bref

- Un Raspberry Pi 3B+ qui **joue en boucle tous les médias de sa carte et de sa clé USB** dès qu'il
  est alimenté.
- **Tout se règle depuis sa page web** : `http://10.0.0.1` sur son hotspot, ou son adresse en câble.
- **Système en lecture seule** : couper le courant n'abîme rien.
- **En cas de doute : reflasher** l'image de référence, ou **Reset Player** en bas de la page (§8).

## 1. Identifier un lecteur

- **Nom** `player-NNN` = étiquette = hostname = SSID du hotspot ; **Settings › NAME** (au redémarrage).
- **Numéro** : le NNN de l'étiquette, fixe, dans `/boot/id`. Il s'ajoute à la fin d'un nom qui ne le
  porte pas : `Lacroix3` devient `Lacroix3-012`. Settings › NAME l'affiche sans le modifier.
- **Version** : le fichier `VERSION` de la partition `boot` (lisible sur tout ordinateur) commence
  par `7.5`. Numéro fixe, Reset Player et turbo désactivé : images d'après la 7.5.1.
- **Alimentation** 5,1 V / 2,5 A. Voyant **rouge** éteint ou clignotant = sous-tension ; aucune
  alerte ne s'affiche à l'écran.
- **Horloge RTC** (DS3231) : activée dans l'image, présente sur certains lecteurs ; sans elle, pas
  de planning (§6).
- **USB** : clé de médias, carte son, clé Wi-Fi (synchro), module radio Nowde, radar LD2450,
  adaptateur DMX FTDI.

## 2. Médias

- **Boucle = tous les médias** de la carte (`/data/media`) et de la clé USB, sous-dossiers compris,
  **triés par chemin** : préfixes `01_`, `02_`… pour fixer l'ordre. Ignorés : dossiers cachés,
  corbeille, dossiers système Windows.
- Depuis la page, cadre **Files** : upload, supprimer, renommer, télécharger. Ajouter ou retirer un
  média relance la boucle au début ; un autre fichier (conduite DMX…) ne l'interrompt pas.
- Un seul média = boucle sans noir. `0_mire.mp4` (la mire de l'image) ne joue que si la carte n'a
  aucun autre média.
- **Format** : MP4 H.264, **1080p maximum** — au-delà, le décodage matériel lâche, le processeur
  sature et le lecteur ne répond plus. Encodage sûr : 1080p, H.264 High 4.1, GOP 1 s, ~10 Mb/s,
  **une seule cadence par lecteur** (§4).
- **Radar** (option, annexe) : pièces dans `oneshot/` (ex. `/data/media/oneshot/1_piece.mp4`), hors
  boucle, déclenchées par un passage ; sans autre média, noir et silence jusqu'au premier passage.
- **DMX** (option, annexe) : la conduite `<média>.dmx` à côté de son média, sortie sur adaptateur
  FTDI.

## 3. Lecteur seul ou synchronisé

- **Seul** : le défaut de l'image, rien à régler.
- **Synchronisé** : un **maître** et des **esclaves**, **un seul maître par groupe**. Deux modes :

| | **Wi-Fi** | **Nowde** (radio) |
|---|---|---|
| Matériel | une clé Wi-Fi USB par lecteur | un module Nowde USB par lecteur |
| Rôle | **Settings › SYNC** › SYNC mode = `master` ou `slave` (à Save, le lecteur redémarre) | le module : **AtomS3** (écran) = maître, **AtomS3 Lite** (LED) = esclave |
| Groupe | SYNC interface = `wlan0` ; SYNC channel : un numéro par groupe | un seul maître à portée radio (annexe) |
| Maître | **Sync options** : volume link, loop gap | volume link `absolute` seulement ; cadre **Nowde** : layer, index for un-numbered media |
| Esclave | rien à régler | cadre **Nowde** : jumpFix, smart join |

- **Contenu** (deux modes) : mêmes préfixes `01_`, `02_`… partout ; même index = même plan, **même
  durée**. Un esclave en retard rejoint le maître ; sans maître, clé ou module, il joue seul.
- **volume link** = `off` (chacun son volume) · `absolute` (celui du maître) · `relative` (le
  maître décale chacun) ; **loop gap** = secondes de noir et de silence en fin de boucle.
- Wi-Fi : synchro **image par image** (`wall`). **Variante câble** : interface `eth0`, même switch.
- **`/boot/hplayer2.conf` l'emporte** : s'il fixe un rôle (`[sync] role`), Settings › SYNC est
  ignoré, et le panneau l'indique. L'image livre ce fichier sans `[sync]`.

## 4. Affichage HDMI

- Mode de base **CEA 16** (1080p 60 Hz), HDMI avec son, signal renforcé pour les câbles longs
  (`/boot/config.txt`, bloc `[pi3]`).
- **Écran allumé avant ou après le lecteur : sans importance.** `hdmi-rehandshake` attend l'écran
  au démarrage (un clignement vers +3 s), le reprend s'il arrive plus tard, puis vérifie chaque
  minute et rétablit l'image quand un écran revient, sans relancer la lecture.
- **auto-refresh** (actif par défaut) : au premier lancement d'un média, l'écran passe à la
  fréquence de sa cadence — 25/50 i/s → 50 Hz, 30/60 → 60 Hz, 24 → 24 Hz si l'écran le
  propose — puis le média repart : 1 à 2 s de noir. Des cadences mélangées refont ce noir à chaque
  changement. **Display › auto-refresh** = `off` · `on — switch, then replay` (défaut) ·
  `on — switch, then restart the player` (~5 s de noir, si l'image ne revient pas). En synchro, les
  esclaves se recalent seuls.
- **Ne pas utiliser Settings › DISPLAY** : il ne connaît que les modes « PC » (DMT), affiche CEA 16
  comme « 1024x768 », et y choisir « 1080p » écrit un mode faux. Changer de mode : `config.txt`.
- Écran récalcitrant : annexe.

## 5. Réseau et accès

- **Hotspot** : chaque lecteur diffuse son Wi-Fi (5 GHz, SSID = son nom) et s'y trouve en
  `10.0.0.1`. Mot de passe communiqué à part.
- **Câble `eth0`** : DHCP sans abandon (un routeur branché plus tard est pris sans redémarrer) ; en
  direct depuis un portable, IPv6 link-local.
- **Page du lecteur** : `http://<adresse>` ; aussi en `https://` (certificat auto-signé : accepter
  l'avertissement). **Settings** (port 4038, http seul) s'ouvre dans la page ; en https, Settings
  donne un lien.
- **ssh** : même adresse, identifiants communiqués à part.
- **Autres Wi-Fi** : profils NetworkManager dans `boot/wifi/` (ou clé USB, `wifi/`), lus au démarrage.

## 6. Son et planning

- **Sorties**, actives ensemble : **jack** (toujours), **HDMI** (peut être coupée, annexe), **carte
  son USB** (branchable lecteur allumé). Les badges Jack / HDMI / USB en haut de la page montrent
  les sorties actives.
- **Planning** (cadre Schedule de la page) : inactif par défaut ; ne s'applique qu'avec une RTC à
  l'heure, sinon le lecteur joue en permanence. **clean slate** : redémarrage 10 min avant
  l'ouverture et 5 min après la fermeture.

## 7. Système

- **Lecture seule** : système et partition `boot` en lecture seule, seul `/data` est inscriptible,
  journaux en RAM.
- **Réglages de la page** (volume, planning, auto-refresh, radar…) : enregistrés dans
  `/data/hplayer2-biennale.cfg`, ils l'emportent ensuite sur `/boot/hplayer2.conf`.
- **Heure** : la RTC si présente ; sinon une fake-clock gardée sur `/data`, recalée par le réseau
  (`datesync`).
- **Turbo désactivé** (`#force_turbo=1`, `#arm_boost=1` dans `config.txt`) : le processeur adapte sa
  fréquence à la charge et chauffe moins. Le remettre : décommenter ces deux lignes. L'image 7.5.1
  l'avait actif.

## 8. Remettre à zéro

- **Reset Player**, en bas de la page : le lecteur redevient comme fraîchement gravé. **Effacés** : les
  médias de la carte sauf `0_mire.mp4`, les réglages de la page, les profils Wi-Fi de synchro, le nom
  (retour à `player-NNN`) ; puis il redémarre. La fenêtre liste ce qui part et ce qui reste, et
  demande le numéro du lecteur : tout autre numéro est refusé. **Conservés** : mot de passe du
  hotspot, mode HDMI, `/boot/hplayer2.conf` (un rôle de synchro écrit là tient toujours).
- **Reflasher** l'image de référence, si la page ne répond plus. Un flash simple (Raspberry Pi Imager, balenaEtcher) donne
  un lecteur nommé `player-000`, à renommer (Settings › NAME), et sans flightbox (le banc de
  gravure l'ajoute).
- **À la main** (image 7.5.1 ou avant, sans le bouton) : Settings › SYNC = `disable`, supprimer les médias (Files), remettre son nom
  (Settings › NAME) ; pour effacer les réglages de la page, voir l'annexe.

## Annexe — détails et commandes

### `/boot/hplayer2.conf` : le rôle au démarrage

Lu au démarrage (`hplayer2@auto`, `/boot/starter.txt`). Absent ou mal formé = seul ; clé inconnue
signalée et ignorée. Exemples : HPlayer2 `extra/boot/hplayer2-biennale-*.conf` (`solo` = l'image).

| section | clés | valeurs |
|---|---|---|
| `[player]` | `profile` | `biennale` · `default` (lecteur générique) |
| `[sync]` | `iface` · `role` · `wall` | `eth0`/`wlan0`/`wlan1`/`auto`/`none` · `master`/`slave`/`none` · `yes` (défaut)/`no` |
| `[schedule]` | `enabled` · `require_rtc` · `open` · `close` · `days` · `reboot` | `days` = 7 chiffres, lundi en premier |
| `[interfaces]` | `nowde` · `radar` · `dmx` | `yes`/`no` (défaut : `nowde` oui, les autres non) |
| `[nowde]` | `link` · `serial` | `auto`/`midi`/`serial` · chemin du port |

- `iface = auto` (ou un rôle sans `iface`) : `wlan0`, puis `wlan1` ; jamais `wint`, la radio du
  hotspot. Un rôle sans son interface joue seul, avec une ligne `!!!` dans le journal.
- **Revenir à `/boot`** (effacer les réglages de la page) : `systemctl stop hplayer2@auto`, effacer
  `/data/hplayer2-biennale.cfg`, `systemctl start hplayer2@auto`.
- Modifier la carte en ssh : `rw`, éditer, `ro` (compteur partagé entre sessions ; `ro -f` force
  le retour en lecture seule).

### Reset Player : `player-reset`

- En ssh : `player-reset` liste sans rien changer ; `player-reset 012` (le numéro du lecteur) lance le
  reset et redémarre. Trace : `journalctl -u player-reset`. Coupé en route : le relancer.
- **Refusé, rien n'est changé** : mauvais numéro, carte sans numéro (écrire celui de l'étiquette dans
  `/boot/id`), aucune mire sur la carte, clé USB qui contient un profil Wi-Fi de synchro.
- Pour garder les médias, les déplacer avant dans `/data/media.parked-<nom>` : le reset n'y touche pas.

### Synchro

- Wi-Fi : Settings › SYNC écrit les profils `boot/wifi/<eth0|wlan0>-sync-AP|STA` (AP = maître,
  STA = esclave). Le maître est en `10.1.0.1` et émet le réseau `synclink-<channel>`.
- Nowde : l'index choisit le clip, l'horloge MIDI (MTC) cale la position. **layer** : nom du groupe
  (`hplayer2`) ; un esclave suit tout layer (`*`) sauf si son module en a reçu un (MillluBridge).
  **index for un-numbered media** : envoyé pour un média sans préfixe (`0` = esclaves arrêtés).
  **jumpFix** : compensation du saut (200 ms). **smart join** : rejoindre en douceur (non par défaut).

### HDMI

- `hdmi-rehandshake` : au démarrage, attend l'écran jusqu'à 20 s et impose le mode
  (`tvservice -e`) ; à +75 s et +150 s, reprend un écran arrivé après (et relance la lecture) ;
  dès +180 s, watcher toutes les 60 s, sans relancer la lecture (au plus 1 fois par 90 s, 3 par
  10 min, 20 par démarrage) ; il rétablit le mode d'auto-refresh (`/run/hdmi-mode`), pas forcément CEA 16.
- Écran récalcitrant : lire ce qu'il annonce (`tvservice -m CEA`), essayer un mode à chaud
  (`tvservice -e "CEA 4 HDMI"`) avant de changer `config.txt`. Petit moniteur DVI :
  `hdmi_drive=1` (sans son).

### Journaux et diagnostic

- Par défaut, **rien n'est écrit sur la carte**. En RAM, lisibles en ssh tant que le lecteur
  tourne : `journalctl` et la ligne d'état `blackbox` (une par minute). Perdus au redémarrage.
- **`diag arm [heures]`**, pour enquêter sur un lecteur : export horaire du journal, archive
  `blackbox` et snapshots d'anomalie, écrits dans la **flightbox** (partition 4, ring buffer de
  512 Mo sans système de fichiers : rien à monter ni à réparer). 72 h par défaut, 336 au plus,
  comptées lecteur allumé. `diag status` · `diag disarm`.
- Lire la flightbox : sur le lecteur, `flightbox status` puis `flightbox dump [N]` (les N derniers
  enregistrements). Carte rapportée, sur un PC Linux : `FLIGHTBOX_DEVICE=/dev/sdX4 flightbox dump`
  (script `flightbox` de Pi-tools).
- `usbfix` : watchdog USB, réinitialise un périphérique bloqué (Nowde) au lieu de figer le lecteur ;
  trace : `journalctl -t usbfix` ; maintenance USB : `touch /run/usbfix.inhibit`, l'effacer après.

### Son — `audiohub`

- `audiohub status` · `audiohub test [jack|hdmi|usb]` · `audiohub mute|unmute hdmi` ; permanent :
  `/data/audiohub.conf` (`mute=hdmi`, `latency_us`). Jack : mix stéréo · HDMI : voies 1-2 · USB : 1:1.
