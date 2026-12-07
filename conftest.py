"""Configuration pytest.

L'ancienne interface PyQt5 est archivée dans ``legacy_classic/`` et n'est plus
testée : ses fichiers ne doivent pas être collectés (ils importent ``pages`` /
``widgets`` qui ne sont plus sur le chemin).
"""

collect_ignore = ["legacy_classic"]