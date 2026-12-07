"""Import central des modèles afin d'enregistrer toutes les tables SQLAlchemy."""
from .role import Role, ROLES_GESTION, ROLES_ADMIN
from .entreprise import Entreprise
from .utilisateur import Utilisateur
from .clients import Client, Fournisseur
from .produit import Produit, Typeproduit
from .stock import MouvementStock, MotifStock
from .piece import Piece, LignePiece, Encaissement, TypePiece, StatutPiece, ModePaiement
from .depense import Depense, CATEGORIES_DEPENSES
from .document import Document, Typedoc, TypeFormat
from .abonnement import PaiementAbonnement, StatutPaiement, WebhookEvenement
from .site import Etablissement, Entrepot, StockEntrepot, TransfertStock
from .commande import Commande, LigneCommande
from .module import ModuleEntreprise
from .agriculture import Exploitation, Parcelle, SaisonAgricole, Culture, OperationAgricole, Recolte
from .systeme import Sequence, UsageMensuel, CacheIA, TauxChange, Journal

__all__ = [n for n in globals() if not n.startswith("_")]
from .whatsapp import MessageWhatsApp
