# Moving from the retired DuckStation backend

Reforged no longer launches DuckStation. Use Beetle PSX HW for HD play or Mednafen for authentic 4:3. A profile that pointed at DuckStation switches to an installed backend automatically. Its DuckStation-only settings are dropped. Difficulty, codes, guide progress and session time are kept.

## Bring your saves

The old card stays untouched in **local/SLUS-00597/memcards**. To use it:

1. Verify your files with the new backend in **Diagnostics → Change paths**.
2. Open **Saves → Manage slots… → Import single slot…**. The file picker opens in the old card's folder. Choose the card, then the slot.
3. Or use **Saves → Import card** to replace the whole card. The current card is backed up first.

Start the game, choose **Data Load** and check your save before removing anything old. DuckStation save states cannot be converted. If your latest progress exists only in a state, load it in DuckStation, save at a green crystal, then import the card.
