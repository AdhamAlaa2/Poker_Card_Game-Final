# Poker Card Game

It's Texas Hold'em in the terminal for 2-10 people playing on the same keyboard. Everyone starts with 100 chips and the blinds are 5/10.

## How to play

Just Python 3, nothing to install:

```
python poker.py
```

Each player presses Enter to see their cards while the others look away. On your turn type `fold`, `call`, `check` or `raise` (or `cards` to see your cards again). Between hands you can add/remove players or give someone more chips.

## Notes

- a tie splits the pot, and there are side pots when someone goes all-in with less chips
- hands are compared on the best 5 of the 7 cards (two three-of-a-kinds like 999 KKK = full house)
- blinds are 5/10 and the dealer moves every hand
- needs 2-10 players with different names

## Tests

`pytest`. There are 25 tests: hand ranks, ties, side pots, typing wrong stuff, and 3000 random hands to check chips never appear or disappear.
