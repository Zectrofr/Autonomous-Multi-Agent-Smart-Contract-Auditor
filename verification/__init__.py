"""AMASCA independent verifier (P1).

This package is the TRUSTED side of the verification boundary: fixtures,
deployment recipes, trusted setup and property oracles. Generated or
hand-authored check code is data (see verification/reference/ and
verification/proposal.py) and never imports or edits anything here.

P1.1 scope: properties, paired fixtures, recipes, oracles, legitimate-behaviour
checks and reference check sequences. No verdict produced here is CONFIRMED:
confirmation additionally needs the P1.2 fresh replay and evidence manifest.
"""
