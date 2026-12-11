"""Fictional display names. Given and family names are combined at random; no real roster is consulted.
Any resemblance of a combination to a real person is coincidental; names are display labels, never model inputs."""

GIVEN = [
    'Aarohi', 'Ada', 'Aiko', 'Alba', 'Alma', 'Amara', 'Anaya', 'Astrid', 'Ayla', 'Beatriz', 'Bianca', 'Brigid', 'Carmen',
    'Chiara', 'Dalia', 'Dagny', 'Eira', 'Elena', 'Elif', 'Ebele', 'Esme', 'Farah', 'Freya', 'Greta', 'Hana', 'Helga',
    'Ines', 'Ingrid', 'Isla', 'Ivy', 'Jana', 'Kaia', 'Kalinda', 'Keziah', 'Lena', 'Liv', 'Lucia', 'Maelle', 'Maja',
    'Malin', 'Mariam', 'Mei', 'Mira', 'Nadia', 'Naledi', 'Nora', 'Noor', 'Oda', 'Olena', 'Paloma', 'Priya', 'Rania',
    'Ronja', 'Saanvi', 'Sakura', 'Selin', 'Signe', 'Siri', 'Sofia', 'Solveig', 'Tala', 'Tamsin', 'Thea', 'Tove', 'Una',
    'Valentina', 'Vera', 'Wanjiru', 'Ximena', 'Yara', 'Yasmin', 'Ylva', 'Zainab', 'Zara', 'Zoe', 'Ebba', 'Iben', 'Kirra',
]

FAMILY = [
    'Aaltonen', 'Abara', 'Alder', 'Almeida', 'Andvik', 'Arslan', 'Bakke', 'Balogun', 'Berglund', 'Birkeland', 'Bjorvatn',
    'Brennan', 'Calder', 'Castellano', 'Dahlberg', 'Delacroix', 'Duarte', 'Eklund', 'Engen', 'Esposito', 'Falk', 'Ferreira',
    'Fjeld', 'Fonseca', 'Garrido', 'Gaustad', 'Halvorsen', 'Haugland', 'Holm', 'Hovde', 'Ibarra', 'Iversen', 'Jaramillo',
    'Kalnins', 'Kapoor', 'Kaur', 'Kowalczyk', 'Kulkarni', 'Lambrecht', 'Lindqvist', 'Lindberg', 'Lunde', 'Mbeki', 'Moreau',
    'Myklebust', 'Nakamura', 'Navarro', 'Nesheim', 'Nyberg', 'Okafor', 'Olander', 'Ortega', 'Petrova', 'Quintero', 'Rasku',
    'Reinholt', 'Rinaldi', 'Rosvold', 'Saetre', 'Salazar', 'Sandvik', 'Sato', 'Skarstein', 'Solberg', 'Strand', 'Sundqvist',
    'Takeda', 'Thorsen', 'Tveit', 'Ueda', 'Valdez', 'Vasquez', 'Vik', 'Volkova', 'Wahl', 'Westby', 'Yilmaz', 'Zielinski',
    'Varela', 'Hagen', 'Mendes', 'Oyelaran', 'Rautio', 'Sjoberg',
]

TEAMS = [
    'Aurora Fjordvale', 'Brimhaven United', 'Copperlake FC', 'Duneholt Athletic', 'Elmshade Rovers', 'Frostmere SK',
    'Glimmervik IF', 'Harrowmoor FC', 'Ironbay Wanderers', 'Juniper Coast FC', 'Kestrelridge SK', 'Lanternvale United',
    'Mistral Harbour FC', 'Northgale Athletic', 'Oakshore Rangers', 'Pinecrest Valkyries', 'Quarrydale FC', 'Ravenmark IL',
    'Saltmarsh City', 'Thistlewick FC', 'Umberfield SK', 'Vesperholm United', 'Willowfjord IF', 'Yarrowgate FC',
]

OPPONENTS = ['Cup opponent A', 'Cup opponent B', 'Cup opponent C', 'Invitational opponent', 'Continental opponent']


def player_names(rng, n):
    if n > len(GIVEN) * len(FAMILY):
        raise ValueError('not enough unique fictional name combinations')
    chosen, seen = [], set()
    while len(chosen) < n:
        name = f'{GIVEN[rng.integers(len(GIVEN))]} {FAMILY[rng.integers(len(FAMILY))]}'
        if name not in seen:
            seen.add(name); chosen.append(name)
    return chosen


def team_names(n):
    if n <= len(TEAMS):
        return TEAMS[:n]
    return [f'{TEAMS[i % len(TEAMS)]} {i // len(TEAMS) + 1}' for i in range(n)]
