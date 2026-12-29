# Stato del progetto

Aggiornato: 28 dicembre 2026. Motore: versione 2.

## Funzioni disponibili

- Tastiera a 88 tasti da mouse, computer e MIDI, con pedale.
- Controlli per eccitazione, corde, perdite, tavola e livelli.
- Sei configurazioni di fabbrica; salvataggio, apertura, annullamento, confronto A/B.
- Analisi: spettro con parziali, decadimento, forma del colpo, risposta della tavola.
- Esportazione dei banchi: suono completo o risposta all'impulso.

## Cambiamenti

**Versione 2 (28 dicembre 2026)**
- Volume delle note pareggiato secondo la percezione, non più secondo l'energia. Nella Gran coda i bassi erano circa 12 dB troppo deboli e gli acutissimi avevano picchi circa 12 dB troppo alti.
- *Uniforma* parte da 100% e *Bassi / acuti* da −6 dB.
- *Contatto acuti* parte da 0,3 ms invece di 0,51: negli acutissimi si sentiva più il colpo della tavola che la nota. Anche il registro medio è un po' più brillante.
- MIDI: ricollegamento automatico, scelta di dispositivo e canale, risposta al tocco, pitch bend.
- Documentazione divisa per argomento.

**Versione 1 (28 dicembre 2026)**
- Prima versione dell'applicazione.

## Verifiche

| Verifica | Esito | Dove |
| --- | --- | --- |
| Test automatici | 12 superati | Linux, Python 3.13 |
| Accordo con `corda_th_v4.py`, a meno del guadagno e con *Contatto acuti* a 0,51 ms | errore da −54 a −80 dB | Linux |
| Audio del browser rispetto a Python | differenza di circa 3 parti su un milione | Chrome su Linux |
| Interfaccia, salvataggio, esportazione | superata | Chrome su Linux |
| MIDI: note, pedale, bend, scollegamento | superata con uno **strumento simulato** | Chrome su Linux |
| Uso su macOS | avviata e provata dall'autore (versione 1) | |

### Da verificare
- MIDI con uno strumento vero, e relativa latenza.
- Equilibrio dei volumi all'ascolto, in cuffia e con casse.
- Firefox. Safari funziona senza MIDI, ma non è stato provato.

## Limiti noti

- Il pedale non fa risuonare le altre corde; *Corde libere* le fa risuonare sempre, anche senza pedale.
- Il pedale è acceso o spento: il mezzo pedale non è gestito.
- Il pitch bend cambia la velocità di lettura, quindi altera leggermente anche il decadimento.
- Con *Contatto acuti* lungo, negli acutissimi il colpo della tavola copre la nota: il contatto dura più del periodo della nota stessa.
- Le note che superano la *Durata massima* vengono sfumate prima di spegnersi.
- GRAFITE non legge ancora i banchi.

## Possibili sviluppi

Senza un ordine stabilito:

- risonanza delle corde legata al pedale;
- riverbero di sala;
- controllo delle manopole da MIDI;
- `sample_player` in GRAFITE per leggere i banchi;
- feltro non lineare del martelletto.
