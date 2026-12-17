import os
import random
import sys
from collections import Counter

# Texas Hold'em in the terminal, everyone plays on the same keyboard.
# Everyone starts with 100 chips, blinds are 5 / 10.

start_chips = 100
small_blind = 5
big_blind = 10

suits = ['♠', '♥', '♦', '♣']
card_ranks = {'2': 2, '3': 3, '4': 4, '5': 5, '6': 6, '7': 7, '8': 8, '9': 9, '10': 10,
              'J': 11, 'Q': 12, 'K': 13, 'A': 14}
hand_names = {9: 'Straight Flush', 8: 'Four of a Kind', 7: 'Full House', 6: 'Flush', 5: 'Straight',
              4: 'Three of a Kind', 3: 'Two Pair', 2: 'Pair', 1: 'High Card'}


def make_deck():
    return [v + s for v in card_ranks for s in suits]


# Hand Evaluation Utilities

def straight_high(ranks):
    # returns the top card of the best straight (or None). ace can also be 1 -> A 2 3 4 5
    ranks = set(ranks)
    if 14 in ranks:
        ranks.add(1)
    for high in range(14, 4, -1):
        if all(high - i in ranks for i in range(5)):
            return high
    return None


def get_hand_rank(cards):
    # best 5 cards out of the 7. returns a tuple, bigger tuple = better hand, same tuple = tie
    ranks = sorted([card_ranks[c[:-1]] for c in cards], reverse=True)
    suit_count = Counter(c[-1] for c in cards)
    flush_suit = next((s for s, n in suit_count.items() if n >= 5), None)
    flush = sorted([card_ranks[c[:-1]] for c in cards if c[-1] == flush_suit], reverse=True)

    # Straight Flush
    if flush and straight_high(flush):
        return 9, straight_high(flush)

    count = Counter(ranks)
    quads = [r for r in count if count[r] == 4]
    trips = sorted([r for r in count if count[r] == 3], reverse=True)
    pairs = sorted([r for r in count if count[r] == 2], reverse=True)

    def kickers(used, n):
        return tuple([r for r in ranks if r not in used][:n])

    if quads:
        return (8, quads[0]) + kickers(quads, 1)
    # Full House (two sets of three also counts, like 999 KKK)
    if trips and (len(trips) > 1 or pairs):
        return 7, trips[0], max(trips[1:] + pairs)
    if flush:
        return (6,) + tuple(flush[:5])  # only the flush cards count
    if straight_high(ranks):
        return 5, straight_high(ranks)
    if trips:
        return (4, trips[0]) + kickers(trips, 2)
    if len(pairs) >= 2:
        return (3, pairs[0], pairs[1]) + kickers(pairs[:2], 1)
    if pairs:
        return (2, pairs[0]) + kickers(pairs, 3)
    return (1,) + tuple(ranks[:5])


def hand_name(rank):
    return hand_names[rank[0]]


# One hand of poker (dealing, betting, side pots)

class Hand:
    streets = [('Pre-flop', 0), ('Flop', 3), ('Turn', 1), ('River', 1)]

    def __init__(self, players, player_chips, rng=None):
        # players[0] is the dealer. player_chips gets updated directly
        self.players = [p for p in players if player_chips[p] > 0]
        if len(self.players) < 2:
            raise ValueError('Need at least 2 players with chips.')
        self.chips = player_chips
        self.deck = make_deck()
        (rng or random).shuffle(self.deck)
        self.cards = {p: [self.deck.pop(), self.deck.pop()] for p in self.players}
        self.ground_cards = []
        self.folded = set()
        self.committed = {p: 0 for p in self.players}  # everything a player put in this hand
        self.bets = {p: 0 for p in self.players}       # only this betting round
        self.current_bet = 0
        self.min_raise = big_blind
        self.street = 0

        # with only 2 players the dealer pays the small blind
        sb = 0 if len(self.players) == 2 else 1
        self.pay(self.players[sb], small_blind)
        self.pay(self.players[(sb + 1) % len(self.players)], big_blind)
        self.current_bet = big_blind
        self.start_betting((sb + 2) % len(self.players))

    def pot(self):
        return sum(self.committed.values())

    def street_name(self):
        return self.streets[self.street][0]

    def in_hand(self):
        return [p for p in self.players if p not in self.folded]

    def to_act(self):
        # whose turn it is, None = betting round is over
        return self.queue[0] if self.queue else None

    def to_call(self, player):
        return min(self.current_bet - self.bets[player], self.chips[player])

    def options(self, player):
        opts = ['fold', 'call' if self.to_call(player) else 'check']
        if self.chips[player] > self.to_call(player):
            opts.append('raise')
        return opts

    def act(self, action, raise_to=None):
        player = self.to_act()
        if action not in self.options(player):
            raise ValueError(f"You can't {action} now. Options: {', '.join(self.options(player))}.")

        if action == 'raise':
            most = self.bets[player] + self.chips[player]
            least = min(self.current_bet + self.min_raise, most)  # all-in for less is ok
            if raise_to is None or not least <= raise_to <= most:
                raise ValueError(f'Raise to an amount from {least} to {most}.')
            self.min_raise = max(self.min_raise, raise_to - self.current_bet)
            self.current_bet = raise_to
            self.pay(player, raise_to - self.bets[player])
            # everybody else has to answer the raise
            self.start_betting(self.players.index(player) + 1, skip=player)
            return
        if action == 'fold':
            self.folded.add(player)
        elif action == 'call':
            self.pay(player, self.to_call(player))
        self.queue.pop(0)
        if len(self.in_hand()) == 1:
            self.queue = []

    def next_street(self):
        self.street += 1
        for _ in range(self.streets[self.street][1]):
            self.ground_cards.append(self.deck.pop())
        self.bets = {p: 0 for p in self.players}
        self.current_bet = 0
        self.min_raise = big_blind
        self.start_betting(1)

    def finished(self):
        return not self.queue and (len(self.in_hand()) == 1 or self.street == 3)

    def settle(self):
        # pays the pot + side pots, splits ties. returns {player: chips won}
        won = Counter()
        left = self.in_hand()
        ranks = {p: get_hand_rank(self.cards[p] + self.ground_cards) for p in left} if len(left) > 1 else {}
        prev = 0
        for level in sorted(set(self.committed.values())):
            amount = sum(min(c, level) - min(c, prev) for c in self.committed.values())
            can_win = [p for p in left if self.committed[p] >= level]
            prev = level
            if not amount:
                continue
            if not can_win:  # only folded players put this much in
                can_win = left
            best = max(ranks[p] for p in can_win) if ranks else None
            winners = [p for p in can_win if not ranks or ranks[p] == best]
            share, odd = divmod(amount, len(winners))
            for i, p in enumerate(winners):
                won[p] += share + (i < odd)  # odd chip goes to the first seat
        for p, c in won.items():
            self.chips[p] += c
        return dict(won)

    def pay(self, player, amount):
        amount = min(amount, self.chips[player])
        self.chips[player] -= amount
        self.bets[player] += amount
        self.committed[player] += amount

    def start_betting(self, first_seat, skip=None):
        n = len(self.players)
        order = [self.players[(first_seat + i) % n] for i in range(n)]
        self.queue = [p for p in order if p != skip and p not in self.folded and self.chips[p] > 0]
        # nobody to bet against -> skip the round
        if len(self.queue) == 1 and skip is None and self.bets[self.queue[0]] >= max(self.bets.values()):
            self.queue = []


# Terminal part

def ask_number(prompt, low, high=None):
    while True:
        try:
            n = int(input(prompt).strip())
        except ValueError:
            print('Please enter a number.')
            continue
        if n >= low and (high is None or n <= high):
            return n
        print(f'Enter a number from {low}' + (f' to {high}.' if high else ' up.'))


def ask_name(prompt, taken):
    while True:
        name = input(prompt).strip()
        if name and name.lower() not in [t.lower() for t in taken]:  # Adham and adham = same person
            return name
        print('Name is empty or already taken.')


def find_player(players, name):
    # so 'sara' finds 'Sara'
    for p in players:
        if p.lower() == name.strip().lower():
            return p
    return None


def clear_screen():
    # blank lines alone weren't enough, you could scroll up and see the cards
    print('\n' * 100)
    os.system('cls' if os.name == 'nt' else 'clear')


def show_cards(hand):
    for p in hand.players:
        input(f'\n{p}, press Enter to see your cards (others look away!)')
        print(f'{p}: {" ".join(hand.cards[p])}')
        input('Press Enter to hide them')
        clear_screen()


def turn_info(hand, player, player_chips):
    print(f"\n{player}'s turn:")
    if hand.ground_cards:
        print('Ground Cards:', ' '.join(hand.ground_cards))
    print(f'Available balance: {player_chips[player]} chips | to call: {hand.to_call(player)} | pot: {hand.pot()}')


def player_turn(hand, player_chips):
    player = hand.to_act()
    turn_info(hand, player, player_chips)
    while True:
        action = input(f"Choose {'/'.join(hand.options(player))} (or 'cards'): ").strip().lower()
        if action == 'cards':
            print(' '.join(hand.cards[player]))
            input('Press Enter to hide them')
            clear_screen()  # so the next player doesn't see them
            turn_info(hand, player, player_chips)
            continue
        if action == 'fold' and 'check' in hand.options(player):
            # folding when you can check for free is almost always a mistake
            sure = input('You can check for free, fold anyway? (y/n): ').strip().lower()
            if sure not in ('y', 'yes'):
                continue
        if action not in hand.options(player):
            # check this first, before asking how much to raise
            print(f"Type one of: {', '.join(hand.options(player))} (or 'cards').")
            continue
        raise_to = None
        try:
            if action == 'raise':
                raise_to = int(input('Raise to (your total bet this round): ').strip())
            hand.act(action, raise_to)
        except ValueError as e:
            print('Please enter a number.' if 'invalid literal' in str(e) else e)
            continue
        msg = f'{player}: {action}' + (f' to {raise_to}' if raise_to else '')
        if player_chips[player] == 0 and action != 'fold':
            msg += ' (ALL-IN)'
        print(msg)
        return


def play_hand(players, player_chips):
    hand = Hand(players, player_chips)
    print(f'\n===== New hand. Dealer: {hand.players[0]}. Blinds posted, pot {hand.pot()} =====')
    show_cards(hand)
    while True:
        while hand.to_act():
            player_turn(hand, player_chips)
        if hand.finished():
            break
        hand.next_street()
        print(f'\n--- {hand.street_name()} --- Ground Cards: {" ".join(hand.ground_cards)}')

    pot, left = hand.pot(), hand.in_hand()
    won = hand.settle()
    print(f'\n===== Result | pot {pot} =====')
    if len(left) > 1:
        print('Ground Cards:', ' '.join(hand.ground_cards))
        for p in left:
            print(f'{p}: {" ".join(hand.cards[p])} -> {hand_name(get_hand_rank(hand.cards[p] + hand.ground_cards))}')
    for p, c in won.items():
        print(f'{p} wins {c} chips')
    print('Chips:', ', '.join(f'{p} {player_chips[p]}' for p in players))


def menu(players, player_chips):
    # returns False when they want to stop
    while True:
        print('\n1) End the game  2) Add a player  3) Remove a player  4) Add chips to a player')
        choice = input('Your choice (Enter = next hand): ').strip()
        if choice == '1':
            return False
        if choice == '2':
            name = ask_name("New player's name: ", players)
            players.append(name)
            player_chips[name] = start_chips
        elif choice in ('3', '4'):
            name = find_player(players, input(f'Which player? ({", ".join(players)}): '))
            if name is None:
                print('No player with that name.')
            elif choice == '3':
                players.remove(name)
                del player_chips[name]
            else:
                player_chips[name] += ask_number('How many chips? ', 1)
        elif choice == '':
            if sum(player_chips[p] > 0 for p in players) >= 2:
                return True
            print('Need at least 2 players with chips. Add a player or some chips.')
        else:
            print('Invalid choice.')


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')  # so the card symbols show on windows
    try:
        players = []
        for i in range(ask_number('Enter the number of players (2-10): ', 2, 10)):
            players.append(ask_name(f'Enter name for Player {i + 1}: ', players))
        player_chips = {p: start_chips for p in players}
        while True:
            play_hand(players, player_chips)
            if not menu(players, player_chips):
                break
            players.append(players.pop(0))  # dealer moves one seat
    except (KeyboardInterrupt, EOFError):
        print()
    print('Thanks for playing!')


if __name__ == '__main__':
    main()
