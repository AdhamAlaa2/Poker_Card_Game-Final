import random

import pytest

import poker
from poker import Hand, hand_name, get_hand_rank, make_deck


def score(text):
    return get_hand_rank(text.split())


def test_deck_has_52_unique_cards():
    assert len(set(make_deck())) == len(make_deck()) == 52


@pytest.mark.parametrize("cards, name", [
    ("A♠ K♠ Q♠ J♠ 10♠ 2♥ 3♦", "Straight Flush"),
    ("A♠ 2♠ 3♠ 4♠ 5♠ K♥ K♦", "Straight Flush"),
    ("9♠ 9♥ 9♦ 9♣ K♠ 2♥ 3♦", "Four of a Kind"),
    ("9♠ 9♥ 9♦ K♣ K♠ 2♥ 3♦", "Full House"),
    ("9♠ 9♥ 9♦ K♣ K♠ K♥ 3♦", "Full House"),  # two sets of three
    ("2♠ 9♠ J♠ K♠ 4♠ K♥ K♦", "Flush"),
    ("A♠ 2♥ 3♠ 4♦ 5♠ K♥ K♦", "Straight"),
    ("7♠ 7♥ 7♦ K♣ Q♠ 2♥ 3♦", "Three of a Kind"),
    ("7♠ 7♥ K♦ K♣ Q♠ 2♥ 3♦", "Two Pair"),
    ("7♠ 7♥ K♦ J♣ Q♠ 2♥ 3♦", "Pair"),
    ("7♠ 8♥ K♦ J♣ Q♠ 2♥ 3♦", "High Card"),
])
def test_hand_names(cards, name):
    assert hand_name(score(cards)) == name


def test_only_the_best_five_cards_count():
    board = "A♠ K♥ Q♦ 9♣ 7♠"
    assert score(board + " 2♥ 3♦") == score(board + " 4♥ 5♦")
    board = "K♠ K♥ Q♦ Q♣ A♠"
    assert score(board + " J♥ J♦") == score(board + " 2♥ 3♦")


def test_flush_uses_flush_cards_only():
    board = "2♠ 5♠ 9♠ J♠ A♥"
    assert score(board + " K♠ 3♦") > score(board + " Q♠ A♦")


def rig(stacks, cards, board):
    # hand with chosen cards so the result is known
    hand = Hand(list(stacks), stacks, rng=random.Random(0))
    hand.cards = {p: c.split() for p, c in cards.items()}
    hand.deck = board.split()[::-1]
    return hand


def play_out(hand):
    while not hand.finished():
        while hand.to_act():
            hand.act("call" if hand.to_call(hand.to_act()) else "check")
        if not hand.finished():
            hand.next_street()


def test_tie_splits_the_pot():
    stacks = {"a": 100, "b": 100}
    hand = rig(stacks, {"a": "2♥ 3♥", "b": "2♦ 3♦"}, "A♠ K♠ Q♦ J♣ 10♥")
    play_out(hand)
    hand.settle()
    assert stacks == {"a": 100, "b": 100}


def test_side_pot_limits_the_short_stack():
    stacks = {"short": 20, "b": 100, "c": 100}
    hand = rig(stacks, {"short": "A♠ A♥", "b": "K♠ K♥", "c": "2♦ 3♣"}, "A♦ 9♠ 8♥ 4♣ J♦")
    assert hand.to_act() == "short"
    hand.act("raise", 20)
    hand.act("raise", 100)
    hand.act("call")
    play_out(hand)
    hand.settle()
    assert stacks == {"short": 60, "b": 160, "c": 0}


def test_big_blind_can_raise_after_calls():
    stacks = {"a": 100, "b": 100, "c": 100}
    hand = Hand(list(stacks), stacks, rng=random.Random(1))
    hand.act("call")
    hand.act("call")
    assert hand.to_act() == "c" and "raise" in hand.options("c")


def test_illegal_actions_are_refused():
    stacks = {"a": 100, "b": 100}
    hand = Hand(list(stacks), stacks, rng=random.Random(1))
    for action in [("check", None), ("raise", 11), ("raise", 500), ("raise", None), ("dance", None)]:
        with pytest.raises(ValueError):
            hand.act(*action)


def test_random_games_never_create_or_lose_chips():
    rng = random.Random(42)
    for _ in range(3000):
        n = rng.randint(2, 6)
        stacks = {f"p{i}": rng.choice([3, 8, 20, 55, 100, 250]) for i in range(n)}
        total = sum(stacks.values())
        hand = Hand(list(stacks), stacks, rng=rng)
        for _ in range(500):
            if hand.finished():
                break
            player = hand.to_act()
            if player is None:
                hand.next_street()
                continue
            action = rng.choice(hand.options(player))
            if action == "raise":
                most = hand.bets[player] + stacks[player]
                least = min(hand.current_bet + hand.min_raise, most)
                hand.act("raise", rng.randint(least, most))
            else:
                hand.act(action)
        assert hand.finished()
        hand.settle()
        assert sum(stacks.values()) == total
        assert min(stacks.values()) >= 0


def test_full_console_game(monkeypatch, capsys):
    answers = iter(["two", "2", "Ann", "Ann", "Bob",  # bad number and repeated name
                    "", "", "", "",                   # look at cards
                    "dance", "call", "check",         # pre-flop
                    "check", "raise", "20", "call",   # flop
                    "check", "check", "check", "check",
                    "", "", "", "", "", "fold",       # next hand ends with a fold
                    "1"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    poker.main()
    out = capsys.readouterr().out
    assert out.count("===== Result") == 2
    assert "Thanks for playing!" in out


def test_raise_not_allowed_and_empty_input(monkeypatch, capsys):
    # Sara goes all-in, Adham can only fold/call. typing raise or nothing must not break it
    answers = iter(['2', 'Adham', 'Sara', '', '', '', '',
                    'call', 'check',            # pre-flop
                    'raise', '90',              # flop: Sara all-in
                    'raise', '', 'call',        # Adham tries raise and empty, then calls
                    '1'])
    prompts = []

    def fake_input(prompt=''):
        prompts.append(prompt)
        return next(answers)
    monkeypatch.setattr('builtins.input', fake_input)
    monkeypatch.setattr('random.shuffle', lambda deck: None)
    poker.main()
    out = capsys.readouterr().out
    # only Sara's raise asks for an amount, Adham's 'raise' gets refused straight away
    assert prompts.count('Raise to (your total bet this round): ') == 1
    assert "Type one of: fold, call (or 'cards')." in out
    assert "You can't  now" not in out
    assert '===== Result' in out


def test_names_ignore_capitals(monkeypatch, capsys):
    answers = iter(['2', 'Adham', 'adham', 'Sara', '', '', '', '', 'fold',
                    '2', 'SARA', 'Omar',     # add player: SARA is taken
                    '4', 'sara', '10',       # add chips with lowercase name
                    '3', ' omar ',           # remove with spaces + lowercase
                    '1'])
    monkeypatch.setattr('builtins.input', lambda prompt='': next(answers))
    poker.main()
    out = capsys.readouterr().out
    assert out.count('Name is empty or already taken.') == 2
    assert 'No player with that name.' not in out


def test_cards_get_hidden_after_looking(monkeypatch, capsys):
    # typing 'cards' on your turn must hide them again before the next player
    log = []
    answers = iter(['2', 'Adham', 'Sara', '', '', '', '', 'cards', '', 'fold', '1'])

    def fake_input(prompt=''):
        log.append(('input', prompt))
        return next(answers)
    monkeypatch.setattr('builtins.input', fake_input)
    monkeypatch.setattr('poker.clear_screen', lambda: log.append(('clear', '')))
    poker.main()
    # deal: clear after each player hides cards
    assert log.count(('clear', '')) == 3
    i = log.index(('input', "Choose fold/call/raise (or 'cards'): "))
    assert log[i + 1] == ('input', 'Press Enter to hide them')
    assert log[i + 2] == ('clear', '')


def test_fold_when_check_is_free_asks_first(monkeypatch, capsys):
    # heads-up: Adham calls, Sara (big blind) can check for free
    answers = iter(['2', 'Adham', 'Sara', '', '', '', '', 'call',
                    'fold', 'n',       # Sara changes her mind
                    'fold', '',        # Enter = no
                    'fold', 'maybe',   # anything else = no
                    'fold', 'Y',       # yes -> folds
                    '1'])
    prompts = []

    def fake_input(prompt=''):
        prompts.append(prompt)
        return next(answers)
    monkeypatch.setattr('builtins.input', fake_input)
    monkeypatch.setattr('poker.clear_screen', lambda: None)
    poker.main()
    out = capsys.readouterr().out
    assert prompts.count('You can check for free, fold anyway? (y/n): ') == 4
    assert out.count('Sara: fold') == 1
    assert 'Adham wins 20 chips' in out


def test_fold_with_a_bet_to_call_does_not_ask(monkeypatch, capsys):
    answers = iter(['2', 'Adham', 'Sara', '', '', '', '', 'fold', '1'])
    prompts = []

    def fake_input(prompt=''):
        prompts.append(prompt)
        return next(answers)
    monkeypatch.setattr('builtins.input', fake_input)
    monkeypatch.setattr('poker.clear_screen', lambda: None)
    poker.main()
    assert 'You can check for free, fold anyway? (y/n): ' not in prompts
    assert 'Adham: fold' in capsys.readouterr().out
