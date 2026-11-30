"""Motif Tangify codé (zd-2, « pièces de A + ombre ») : le décor porte la position absolue.

  champ.py   : champ de coins (le code), contraintes et génération ;
  dessin.py  : géométrie des pièces (reprise du dépôt tangify, zd-2) et tracés SVG ;
  lecteur.py : décodeur (image -> correspondances image / boîte), côté moteur.
Les champs (champ_S.npy, champ_M.npy, champ_L.npy) sont la clé : comme le dictionnaire, ils restent côté moteur.
"""
