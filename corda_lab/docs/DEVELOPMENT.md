# Sviluppo

## Preparazione

Servono Python 3.8+ e numpy. Non ci sono altre dipendenze, né compilazione: si modifica un file e si ricarica la pagina. Dopo una modifica ai file Python va riavviato il programma.

```bash
python3 corda_app.py --no-browser --porta 9000   # istanza separata per le prove
python3 -m unittest                              # verifiche, meno di un minuto
```

## Che cosa controllano i test

| Area | Verifiche |
| --- | --- |
| Modello | accordatura, doppio decadimento, stabilità ai valori estremi |
| Volume | note equilibrate e senza saturazione, per ogni configurazione di fabbrica |
| Parametri | rifiuto dei valori errati, separazione tra parametri vivi e non |
| Banco | scrittura e lettura identiche, danni riconosciuti |
| Server | salvataggio, accesso solo locale, esportazione |
| Coerenza | la risposta all'impulso esportata ricostruisce il suono completo |

L'interfaccia non ha test automatici nella cartella. Dopo una modifica a `app.js` conviene provare almeno: suonare, muovere una manopola di ogni riquadro, annullare, passare tra A e B, salvare, esportare.

## Convenzioni

- Codice, commenti e interfaccia in italiano; campi dei file in inglese, per l'uso in GRAFITE.
- La fisica sta solo in `motore.py`, che non deve dipendere dal resto.
- Nessuna dipendenza oltre a numpy, salvo un vantaggio concreto.
- Le funzioni doppie Python/JavaScript elencate in [ARCHITECTURE](ARCHITECTURE.md) si modificano insieme.
- I file si scrivono sempre tramite un temporaneo e una rinomina.
- Aggiornare la documentazione nella stessa modifica e registrare le verifiche in [STATUS](STATUS.md).

## Aggiungere un parametro

1. Inserirlo in `PARAMETRI`: `_p` per una manopola, `_s` per una scelta.
2. Decidere `vivo`: `True` solo se il browser può applicarlo senza ricalcolare le note.
3. Usarlo in `motore.py`; se è vivo e agisce su colpo o volume, anche in `app.js`.
4. Aggiungere `<div data-slot="nome"></div>` in `web/index.html`.
5. Scegliere un valore iniziale che lasci invariato il suono: così le configurazioni esistenti restano valide.

Validazione, salvataggio, annullamento ed esportazione funzionano senza altre modifiche.

## Aggiungere una configurazione di fabbrica

Aggiungerla a `DI_FABBRICA` indicando solo i parametri diversi da quelli iniziali. I test ne controllano automaticamente il volume.

## Versioni

| Che cosa cambia | Che cosa aggiornare |
| --- | --- |
| Il suono a parità di parametri | `VERSIONE` in `motore.py`; se serve, la conversione in `leggi_documento` |
| La struttura delle configurazioni | `version` in `documento` e `leggi_documento` |
| La struttura del banco | `VERSIONE` in `banco.py` o `schema_version`, e [FORMATS](FORMATS.md) |

## Problemi frequenti

| Sintomo | Causa probabile |
| --- | --- |
| "Il programma non risponde" | il terminale è stato chiuso: riavviare `corda_app.py` |
| Il MIDI arriva ma non si sente | serve un clic sulla pagina dopo il caricamento |
| Permesso MIDI negato | cambiarlo dall'icona accanto all'indirizzo |
| Permesso MIDI richiesto di nuovo | l'indirizzo è cambiato: la porta 8765 era occupata da un'altra istanza |
| Le modifiche a Python non hanno effetto | riavviare il programma |
