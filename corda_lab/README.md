# Corda

Laboratorio nel browser per provare corde pizzicate e percosse con un modello fisico. Quando un suono ti convince puoi salvarne la configurazione ed esportare le note in un file binario.

## Avvio

```bash
cd corda_lab
python3 corda_app.py
```

Si apre il browser. Servono Python 3.8 o successivo e numpy (`python3 -m pip install numpy`). Per chiudere: Ctrl+C nel terminale. Il programma risponde solo a questo computer.

Per provare il motore 3 usa `python3 corda_app.py --candidate`.
La pagina indica “Anteprima v3”. Il livello è attenuato di 15 dB
rispetto alla v2. Il motore selezionato vale anche per le esportazioni.
Le due versioni condividono le cartelle di salvataggio. Usa nomi distinti
per confrontare i file. Vedi [note tecniche](../docs/PREVIEW.md).

## Come si usa

| Azione | Come |
| --- | --- |
| Suonare | clic sui tasti, tasti A–P del computer, oppure uno strumento MIDI |
| Cambiare ottava / pedale | Z e X / barra spaziatrice |
| Regolare una manopola | trascina in verticale; Maiusc per la regolazione fine; doppio clic per il valore iniziale; oppure scrivi il numero |
| Annullare | ↶ oppure Cmd+Z |
| Confrontare due suoni | **A → B** copia, poi modifica una delle due e passa dall'una all'altra |
| Capire un controllo | tieni il puntatore sopra la manopola |

I tasti sbiaditi sono note ancora da calcolare: premendone uno, viene calcolato per primo.

**Che cosa ha effetto subito:** eccitazione, smorzatore, uniforma, bassi / acuti. **Che cosa ricalcola le note:** corde, perdite, corde libere, tavola, durata massima.

## Strumento MIDI

1. Collega lo strumento e apri **MIDI**, a destra sopra la tastiera.
2. Premi **Collega** e accetta la richiesta del browser. Serve solo la prima volta.

Da lì in poi il collegamento è automatico, anche se lo strumento viene staccato e riattaccato. Funzionano note con dinamica, pedale di risonanza e pitch bend (±2 semitoni). Nel pannello puoi scegliere dispositivo, canale e risposta al tocco.

Dopo aver ricaricato la pagina serve un clic prima di suonare: è una regola del browser per l'audio. Safari non supporta il MIDI.

## Volume

**Uniforma** pareggia il volume *percepito* delle note: a 100% sono equilibrate, a 0% restano i livelli naturali del modello. **Bassi / acuti** inclina il risultato: valori negativi rinforzano i bassi e attenuano gli acuti.

Anche due configurazioni diverse vengono portate allo stesso volume, così il confronto A/B è corretto. Gli altoparlanti piccoli riproducono male le note sotto il Do2: per giudicarle servono cuffie o casse.

## File

| Cartella | Contenuto |
| --- | --- |
| `configurazioni/` | configurazioni salvate, `.json` |
| `banchi/` | banchi di note esportati, `.gbk` |

**Apri file…** accetta entrambi: ogni banco contiene anche la configurazione che lo ha generato. Per controllare un banco o estrarne una nota:

```bash
python3 banco.py "banchi/Gran coda.gbk"
python3 banco.py "banchi/Gran coda.gbk" --estrai 60 do4.wav
```

## Documentazione

| Documento | Contenuto |
| --- | --- |
| [ARCHITECTURE](docs/ARCHITECTURE.md) | come è diviso il programma e come circolano i dati |
| [MODEL](docs/MODEL.md) | la fisica, le formule e le approssimazioni |
| [FORMATS](docs/FORMATS.md) | configurazioni e banchi, byte per byte |
| [DEVELOPMENT](docs/DEVELOPMENT.md) | regole, verifiche e come aggiungere funzioni |
| [STATUS](docs/STATUS.md) | cosa funziona, cosa è verificato, cosa manca |
