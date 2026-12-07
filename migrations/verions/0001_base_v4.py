"""Socle v4 : schéma complet d'IAPME à la livraison de la v4 (point de départ d'Alembic).

Une base créée avant Alembic (au démarrage, `create_all`) contient déjà ces tables : elle est alors simplement marquée à ce niveau, sans rien recréer.
Les évolutions suivantes passent par `alembic revision --autogenerate`.

Revision ID: 0001
Revises: 
Create Date: 2026-11-23 21:44:01.783806
"""
from alembic import context, op
import sqlalchemy as sa


revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    if not context.is_offline_mode() and sa.inspect(op.get_bind()).has_table("entreprises"):
        return                                    # base déjà créée par l'application : rien à faire, Alembic la marque à ce niveau
    op.create_table('entreprises',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('nom', sa.String(length=150), nullable=False),
    sa.Column('email', sa.String(length=255), nullable=False),
    sa.Column('telephone', sa.String(length=30), nullable=True),
    sa.Column('adresse', sa.String(length=255), nullable=True),
    sa.Column('ville', sa.String(length=100), nullable=True),
    sa.Column('code_postal', sa.String(length=20), nullable=True),
    sa.Column('pays', sa.String(length=2), nullable=False),
    sa.Column('devise', sa.String(length=3), nullable=False),
    sa.Column('langue', sa.String(length=5), nullable=False),
    sa.Column('fuseau', sa.String(length=60), nullable=False),
    sa.Column('secteur_activite', sa.String(length=150), nullable=True),
    sa.Column('site_web', sa.String(length=255), nullable=True),
    sa.Column('numero_fiscal', sa.String(length=60), nullable=True),
    sa.Column('tva_defaut', sa.Numeric(precision=5, scale=2), nullable=False),
    sa.Column('prefixe_facture', sa.String(length=10), nullable=False),
    sa.Column('prefixe_devis', sa.String(length=10), nullable=False),
    sa.Column('prefixe_avoir', sa.String(length=10), nullable=False),
    sa.Column('delai_paiement_jours', sa.Integer(), nullable=False),
    sa.Column('coordonnees_paiement', sa.Text(), nullable=True),
    sa.Column('mentions', sa.Text(), nullable=True),
    sa.Column('conditions_defaut', sa.Text(), nullable=True),
    sa.Column('stock_negatif', sa.Boolean(), nullable=False),
    sa.Column('relances_auto', sa.Boolean(), nullable=False),
    sa.Column('api_key', sa.String(length=100), nullable=False),
    sa.Column('plan', sa.String(length=20), nullable=False),
    sa.Column('plan_fin', sa.DateTime(timezone=True), nullable=True),
    sa.Column('essai_fin', sa.DateTime(timezone=True), nullable=True),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('entreprises', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_entreprises_api_key'), ['api_key'], unique=True)
        batch_op.create_index(batch_op.f('ix_entreprises_email'), ['email'], unique=True)
        batch_op.create_index(batch_op.f('ix_entreprises_id'), ['id'], unique=False)

    op.create_table('taux_change',
    sa.Column('devise', sa.String(length=3), nullable=False),
    sa.Column('taux_par_eur', sa.Numeric(precision=20, scale=8), nullable=False),
    sa.Column('source', sa.String(length=20), nullable=False),
    sa.Column('maj_le', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('devise')
    )
    op.create_table('webhooks_evenements',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('fournisseur', sa.String(length=20), nullable=False),
    sa.Column('evenement_id', sa.String(length=200), nullable=False),
    sa.Column('type', sa.String(length=80), nullable=True),
    sa.Column('recu_le', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('fournisseur', 'evenement_id', name='uq_webhook')
    )
    op.create_table('cache_ia',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entreprise_id', sa.Integer(), nullable=False),
    sa.Column('cle', sa.String(length=64), nullable=False),
    sa.Column('reponse', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('entreprise_id', 'cle', name='uq_cache_ia')
    )
    op.create_table('clients',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entreprise_id', sa.Integer(), nullable=False),
    sa.Column('nom', sa.String(length=150), nullable=False),
    sa.Column('contact', sa.String(length=150), nullable=True),
    sa.Column('email', sa.String(length=255), nullable=True),
    sa.Column('telephone', sa.String(length=30), nullable=True),
    sa.Column('adresse', sa.String(length=255), nullable=True),
    sa.Column('ville', sa.String(length=100), nullable=True),
    sa.Column('pays', sa.String(length=2), nullable=True),
    sa.Column('numero_fiscal', sa.String(length=60), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('clients', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_clients_email'), ['email'], unique=False)
        batch_op.create_index(batch_op.f('ix_clients_entreprise_id'), ['entreprise_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_clients_id'), ['id'], unique=False)

    op.create_table('etablissements',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entreprise_id', sa.Integer(), nullable=False),
    sa.Column('nom', sa.String(length=150), nullable=False),
    sa.Column('type_etablissement', sa.String(length=20), nullable=False),
    sa.Column('adresse', sa.String(length=255), nullable=True),
    sa.Column('ville', sa.String(length=100), nullable=True),
    sa.Column('telephone', sa.String(length=30), nullable=True),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('etablissements', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_etablissements_entreprise_id'), ['entreprise_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_etablissements_id'), ['id'], unique=False)

    op.create_table('exploitations',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entreprise_id', sa.Integer(), nullable=False),
    sa.Column('nom', sa.String(length=150), nullable=False),
    sa.Column('localisation', sa.String(length=255), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('exploitations', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_exploitations_entreprise_id'), ['entreprise_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_exploitations_id'), ['id'], unique=False)

    op.create_table('fournisseurs',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entreprise_id', sa.Integer(), nullable=False),
    sa.Column('nom', sa.String(length=150), nullable=False),
    sa.Column('email', sa.String(length=255), nullable=True),
    sa.Column('telephone', sa.String(length=30), nullable=True),
    sa.Column('adresse', sa.String(length=255), nullable=True),
    sa.Column('pays', sa.String(length=2), nullable=True),
    sa.Column('numero_fiscal', sa.String(length=60), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('fournisseurs', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_fournisseurs_entreprise_id'), ['entreprise_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_fournisseurs_id'), ['id'], unique=False)

    op.create_table('modules_entreprise',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entreprise_id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=30), nullable=False),
    sa.Column('actif', sa.Boolean(), nullable=False),
    sa.Column('active_le', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('entreprise_id', 'code', name='uq_module_entreprise')
    )
    with op.batch_alter_table('modules_entreprise', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_modules_entreprise_entreprise_id'), ['entreprise_id'], unique=False)

    op.create_table('paiements_abonnement',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entreprise_id', sa.Integer(), nullable=False),
    sa.Column('plan', sa.String(length=20), nullable=False),
    sa.Column('cycle', sa.String(length=10), nullable=False),
    sa.Column('fournisseur', sa.String(length=20), nullable=False),
    sa.Column('statut', sa.Enum('EN_ATTENTE', 'REUSSI', 'ECHOUE', 'REMBOURSE', 'ANNULE', name='statut_paiement'), nullable=False),
    sa.Column('montant_eur', sa.Numeric(precision=12, scale=2), nullable=False),
    sa.Column('devise', sa.String(length=3), nullable=False),
    sa.Column('montant', sa.Numeric(precision=16, scale=4), nullable=False),
    sa.Column('palier_ppp', sa.Numeric(precision=4, scale=2), nullable=False),
    sa.Column('reference', sa.String(length=80), nullable=False),
    sa.Column('transaction_externe_id', sa.String(length=255), nullable=True),
    sa.Column('url_paiement', sa.String(length=1000), nullable=True),
    sa.Column('pays_paiement', sa.String(length=2), nullable=True),
    sa.Column('alerte', sa.Boolean(), nullable=False),
    sa.Column('date_paiement', sa.DateTime(timezone=True), nullable=True),
    sa.Column('periode_fin', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('reference')
    )
    with op.batch_alter_table('paiements_abonnement', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_paiements_abonnement_entreprise_id'), ['entreprise_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_paiements_abonnement_id'), ['id'], unique=False)
        batch_op.create_index(batch_op.f('ix_paiements_abonnement_transaction_externe_id'), ['transaction_externe_id'], unique=False)

    op.create_table('produits',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entreprise_id', sa.Integer(), nullable=False),
    sa.Column('nom', sa.String(length=150), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('reference', sa.String(length=100), nullable=True),
    sa.Column('code_barres', sa.String(length=64), nullable=True),
    sa.Column('categorie', sa.String(length=80), nullable=True),
    sa.Column('type_produit', sa.Enum('PRODUIT', 'SERVICE', name='type_produit'), nullable=False),
    sa.Column('prix_vente', sa.Numeric(precision=16, scale=4), nullable=False),
    sa.Column('prix_achat', sa.Numeric(precision=16, scale=4), nullable=False),
    sa.Column('tva', sa.Numeric(precision=5, scale=2), nullable=True),
    sa.Column('unite', sa.String(length=30), nullable=True),
    sa.Column('suivi_stock', sa.Boolean(), nullable=False),
    sa.Column('stock', sa.Numeric(precision=14, scale=3), nullable=False),
    sa.Column('seuil_alerte', sa.Numeric(precision=14, scale=3), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('entreprise_id', 'reference', name='uq_produit_reference')
    )
    with op.batch_alter_table('produits', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_produits_categorie'), ['categorie'], unique=False)
        batch_op.create_index(batch_op.f('ix_produits_code_barres'), ['code_barres'], unique=False)
        batch_op.create_index(batch_op.f('ix_produits_entreprise_id'), ['entreprise_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_produits_id'), ['id'], unique=False)

    op.create_table('saisons_agricoles',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entreprise_id', sa.Integer(), nullable=False),
    sa.Column('nom', sa.String(length=100), nullable=False),
    sa.Column('date_debut', sa.Date(), nullable=False),
    sa.Column('date_fin', sa.Date(), nullable=True),
    sa.Column('cloturee', sa.Boolean(), nullable=False),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('saisons_agricoles', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_saisons_agricoles_entreprise_id'), ['entreprise_id'], unique=False)

    op.create_table('sequences',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entreprise_id', sa.Integer(), nullable=False),
    sa.Column('cle', sa.String(length=40), nullable=False),
    sa.Column('valeur', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('entreprise_id', 'cle', name='uq_sequence')
    )
    op.create_table('usages_mensuels',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entreprise_id', sa.Integer(), nullable=False),
    sa.Column('periode', sa.String(length=7), nullable=False),
    sa.Column('pieces', sa.Integer(), nullable=False),
    sa.Column('ocr_documents', sa.Integer(), nullable=False),
    sa.Column('ocr_pages', sa.Integer(), nullable=False),
    sa.Column('ocr_sans_ia', sa.Integer(), nullable=False),
    sa.Column('ia_appels', sa.Integer(), nullable=False),
    sa.Column('ia_tokens_entree', sa.Integer(), nullable=False),
    sa.Column('ia_tokens_sortie', sa.Integer(), nullable=False),
    sa.Column('ia_tokens_evites', sa.Integer(), nullable=False),
    sa.Column('ia_cache_hits', sa.Integer(), nullable=False),
    sa.Column('assistant_local', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('entreprise_id', 'periode', name='uq_usage')
    )
    with op.batch_alter_table('usages_mensuels', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_usages_mensuels_entreprise_id'), ['entreprise_id'], unique=False)

    op.create_table('utilisateurs',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entreprise_id', sa.Integer(), nullable=False),
    sa.Column('nom', sa.String(length=100), nullable=False),
    sa.Column('prenom', sa.String(length=100), nullable=False),
    sa.Column('email', sa.String(length=255), nullable=False),
    sa.Column('telephone', sa.String(length=30), nullable=True),
    sa.Column('password_hasher', sa.String(length=255), nullable=False),
    sa.Column('role', sa.Enum('OWNER', 'ADMIN', 'MANAGER', 'EMPLOYEE', name='role_utilisateur'), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('is_verified', sa.Boolean(), nullable=False),
    sa.Column('last_login', sa.DateTime(timezone=True), nullable=True),
    sa.Column('echecs_connexion', sa.Integer(), nullable=True),
    sa.Column('verrouille_jusqua', sa.DateTime(timezone=True), nullable=True),
    sa.Column('version_session', sa.Integer(), nullable=True),
    sa.Column('mdp_change_le', sa.DateTime(timezone=True), nullable=True),
    sa.Column('totp_actif', sa.Boolean(), nullable=True),
    sa.Column('totp_secret', sa.String(length=255), nullable=True),
    sa.Column('totp_dernier_pas', sa.Integer(), nullable=True),
    sa.Column('codes_secours', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('utilisateurs', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_utilisateurs_email'), ['email'], unique=True)
        batch_op.create_index(batch_op.f('ix_utilisateurs_entreprise_id'), ['entreprise_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_utilisateurs_id'), ['id'], unique=False)

    op.create_table('documents',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entreprise_id', sa.Integer(), nullable=False),
    sa.Column('utilisateur_id', sa.Integer(), nullable=True),
    sa.Column('nom', sa.String(length=255), nullable=False),
    sa.Column('type_document', sa.Enum('FACTURE_FOURNISSEUR', 'TICKET', 'DEVIS', 'IMPORT', 'AUTRES', name='type_document'), nullable=False),
    sa.Column('format', sa.Enum('PDF', 'PNG', 'JPG', 'JPEG', 'WEBP', 'XLSX', 'XLSM', 'CSV', 'AUTRE', name='format_document'), nullable=False),
    sa.Column('chemin_fichier', sa.String(length=500), nullable=False),
    sa.Column('taille', sa.Integer(), nullable=False),
    sa.Column('hash_sha256', sa.String(length=64), nullable=False),
    sa.Column('texte_ocr', sa.Text(), nullable=True),
    sa.Column('moteur_ocr', sa.String(length=30), nullable=True),
    sa.Column('pages', sa.Integer(), nullable=False),
    sa.Column('confiance', sa.Float(), nullable=True),
    sa.Column('donnees_extraites', sa.JSON(), nullable=True),
    sa.Column('ia_utilisee', sa.Boolean(), nullable=False),
    sa.Column('tokens_ia', sa.Integer(), nullable=False),
    sa.Column('statut_traitement', sa.String(length=15), nullable=False),
    sa.Column('erreur', sa.String(length=255), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['utilisateur_id'], ['utilisateurs.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('entreprise_id', 'hash_sha256', name='uq_document_hash')
    )
    with op.batch_alter_table('documents', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_documents_entreprise_id'), ['entreprise_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_documents_hash_sha256'), ['hash_sha256'], unique=False)
        batch_op.create_index(batch_op.f('ix_documents_id'), ['id'], unique=False)

    op.create_table('entrepots',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entreprise_id', sa.Integer(), nullable=False),
    sa.Column('nom', sa.String(length=150), nullable=False),
    sa.Column('etablissement_id', sa.Integer(), nullable=True),
    sa.Column('principal', sa.Boolean(), nullable=False),
    sa.Column('adresse', sa.String(length=255), nullable=True),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['etablissement_id'], ['etablissements.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('entrepots', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_entrepots_entreprise_id'), ['entreprise_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_entrepots_id'), ['id'], unique=False)

    op.create_table('journal',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entreprise_id', sa.Integer(), nullable=False),
    sa.Column('utilisateur_id', sa.Integer(), nullable=True),
    sa.Column('action', sa.String(length=60), nullable=False),
    sa.Column('entite', sa.String(length=40), nullable=True),
    sa.Column('entite_id', sa.Integer(), nullable=True),
    sa.Column('detail', sa.String(length=255), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['utilisateur_id'], ['utilisateurs.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('journal', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_journal_entreprise_id'), ['entreprise_id'], unique=False)

    op.create_table('parcelles',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entreprise_id', sa.Integer(), nullable=False),
    sa.Column('exploitation_id', sa.Integer(), nullable=False),
    sa.Column('nom', sa.String(length=150), nullable=False),
    sa.Column('superficie_ha', sa.Numeric(precision=12, scale=3), nullable=False),
    sa.Column('type_sol', sa.String(length=80), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['exploitation_id'], ['exploitations.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('parcelles', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_parcelles_entreprise_id'), ['entreprise_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_parcelles_exploitation_id'), ['exploitation_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_parcelles_id'), ['id'], unique=False)

    op.create_table('cultures',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entreprise_id', sa.Integer(), nullable=False),
    sa.Column('parcelle_id', sa.Integer(), nullable=False),
    sa.Column('saison_id', sa.Integer(), nullable=True),
    sa.Column('nom', sa.String(length=120), nullable=False),
    sa.Column('variete', sa.String(length=120), nullable=True),
    sa.Column('produit_id', sa.Integer(), nullable=True),
    sa.Column('superficie_ha', sa.Numeric(precision=12, scale=3), nullable=False),
    sa.Column('date_semis', sa.Date(), nullable=True),
    sa.Column('date_recolte_prevue', sa.Date(), nullable=True),
    sa.Column('rendement_prevu_ha', sa.Numeric(precision=14, scale=3), nullable=True),
    sa.Column('statut', sa.String(length=15), nullable=False),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['parcelle_id'], ['parcelles.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['produit_id'], ['produits.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['saison_id'], ['saisons_agricoles.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('cultures', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_cultures_entreprise_id'), ['entreprise_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_cultures_id'), ['id'], unique=False)
        batch_op.create_index(batch_op.f('ix_cultures_parcelle_id'), ['parcelle_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_cultures_saison_id'), ['saison_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_cultures_statut'), ['statut'], unique=False)

    op.create_table('depenses',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entreprise_id', sa.Integer(), nullable=False),
    sa.Column('fournisseur_id', sa.Integer(), nullable=True),
    sa.Column('fournisseur_nom', sa.String(length=150), nullable=True),
    sa.Column('date_depense', sa.Date(), nullable=False),
    sa.Column('categorie', sa.String(length=40), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('devise', sa.String(length=3), nullable=False),
    sa.Column('taux_change', sa.Numeric(precision=18, scale=8), nullable=False),
    sa.Column('montant_ht', sa.Numeric(precision=16, scale=4), nullable=False),
    sa.Column('montant_tva', sa.Numeric(precision=16, scale=4), nullable=False),
    sa.Column('montant_ttc', sa.Numeric(precision=16, scale=4), nullable=False),
    sa.Column('mode_paiement', sa.String(length=30), nullable=True),
    sa.Column('statut', sa.String(length=10), nullable=False),
    sa.Column('reference', sa.String(length=80), nullable=True),
    sa.Column('document_id', sa.Integer(), nullable=True),
    sa.Column('source', sa.String(length=12), nullable=False),
    sa.Column('confiance', sa.Float(), nullable=True),
    sa.Column('cree_par', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['cree_par'], ['utilisateurs.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['document_id'], ['documents.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['fournisseur_id'], ['fournisseurs.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('depenses', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_depenses_categorie'), ['categorie'], unique=False)
        batch_op.create_index(batch_op.f('ix_depenses_date_depense'), ['date_depense'], unique=False)
        batch_op.create_index(batch_op.f('ix_depenses_entreprise_id'), ['entreprise_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_depenses_id'), ['id'], unique=False)

    op.create_table('pieces',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entreprise_id', sa.Integer(), nullable=False),
    sa.Column('type_piece', sa.Enum('DEVIS', 'FACTURE', 'AVOIR', name='type_piece'), nullable=False),
    sa.Column('numero', sa.String(length=50), nullable=True),
    sa.Column('statut', sa.Enum('BROUILLON', 'EMIS', 'ACCEPTE', 'REFUSE', 'PARTIEL', 'PAYE', 'ANNULE', name='statut_piece'), nullable=False),
    sa.Column('client_id', sa.Integer(), nullable=True),
    sa.Column('client_nom', sa.String(length=150), nullable=True),
    sa.Column('devise', sa.String(length=3), nullable=False),
    sa.Column('taux_change', sa.Numeric(precision=18, scale=8), nullable=False),
    sa.Column('sous_total', sa.Numeric(precision=16, scale=4), nullable=False),
    sa.Column('total_tva', sa.Numeric(precision=16, scale=4), nullable=False),
    sa.Column('total', sa.Numeric(precision=16, scale=4), nullable=False),
    sa.Column('montant_paye', sa.Numeric(precision=16, scale=4), nullable=False),
    sa.Column('date_emission', sa.Date(), nullable=False),
    sa.Column('date_echeance', sa.Date(), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('conditions', sa.Text(), nullable=True),
    sa.Column('source_piece_id', sa.Integer(), nullable=True),
    sa.Column('canal', sa.String(length=20), nullable=False),
    sa.Column('jeton_public', sa.String(length=64), nullable=True),
    sa.Column('cle_idempotence', sa.String(length=64), nullable=True),
    sa.Column('nb_relances', sa.Integer(), nullable=False),
    sa.Column('derniere_relance', sa.DateTime(timezone=True), nullable=True),
    sa.Column('cree_par', sa.Integer(), nullable=True),
    sa.Column('entrepot_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['client_id'], ['clients.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['cree_par'], ['utilisateurs.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['entrepot_id'], ['entrepots.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['source_piece_id'], ['pieces.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('entreprise_id', 'cle_idempotence', name='uq_piece_idempotence'),
    sa.UniqueConstraint('entreprise_id', 'numero', name='uq_piece_numero')
    )
    with op.batch_alter_table('pieces', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_pieces_client_id'), ['client_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_pieces_date_echeance'), ['date_echeance'], unique=False)
        batch_op.create_index(batch_op.f('ix_pieces_entreprise_id'), ['entreprise_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_pieces_id'), ['id'], unique=False)
        batch_op.create_index(batch_op.f('ix_pieces_jeton_public'), ['jeton_public'], unique=True)
        batch_op.create_index(batch_op.f('ix_pieces_statut'), ['statut'], unique=False)
        batch_op.create_index(batch_op.f('ix_pieces_type_piece'), ['type_piece'], unique=False)

    op.create_table('stocks_entrepot',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entreprise_id', sa.Integer(), nullable=False),
    sa.Column('entrepot_id', sa.Integer(), nullable=False),
    sa.Column('produit_id', sa.Integer(), nullable=False),
    sa.Column('quantite', sa.Numeric(precision=14, scale=3), nullable=False),
    sa.ForeignKeyConstraint(['entrepot_id'], ['entrepots.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['produit_id'], ['produits.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('entrepot_id', 'produit_id', name='uq_stock_entrepot')
    )
    with op.batch_alter_table('stocks_entrepot', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_stocks_entrepot_entrepot_id'), ['entrepot_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_stocks_entrepot_entreprise_id'), ['entreprise_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_stocks_entrepot_produit_id'), ['produit_id'], unique=False)

    op.create_table('transferts_stock',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entreprise_id', sa.Integer(), nullable=False),
    sa.Column('produit_id', sa.Integer(), nullable=False),
    sa.Column('depuis_entrepot_id', sa.Integer(), nullable=False),
    sa.Column('vers_entrepot_id', sa.Integer(), nullable=False),
    sa.Column('quantite', sa.Numeric(precision=14, scale=3), nullable=False),
    sa.Column('note', sa.String(length=255), nullable=True),
    sa.Column('utilisateur_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['depuis_entrepot_id'], ['entrepots.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['produit_id'], ['produits.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['utilisateur_id'], ['utilisateurs.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['vers_entrepot_id'], ['entrepots.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('transferts_stock', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_transferts_stock_entreprise_id'), ['entreprise_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_transferts_stock_produit_id'), ['produit_id'], unique=False)

    op.create_table('commandes',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entreprise_id', sa.Integer(), nullable=False),
    sa.Column('sens', sa.String(length=12), nullable=False),
    sa.Column('numero', sa.String(length=50), nullable=False),
    sa.Column('statut', sa.String(length=15), nullable=False),
    sa.Column('client_id', sa.Integer(), nullable=True),
    sa.Column('fournisseur_id', sa.Integer(), nullable=True),
    sa.Column('tiers_nom', sa.String(length=150), nullable=True),
    sa.Column('devise', sa.String(length=3), nullable=False),
    sa.Column('taux_change', sa.Numeric(precision=18, scale=8), nullable=False),
    sa.Column('sous_total', sa.Numeric(precision=16, scale=4), nullable=False),
    sa.Column('total_tva', sa.Numeric(precision=16, scale=4), nullable=False),
    sa.Column('total', sa.Numeric(precision=16, scale=4), nullable=False),
    sa.Column('date_commande', sa.Date(), nullable=False),
    sa.Column('date_prevue', sa.Date(), nullable=True),
    sa.Column('entrepot_id', sa.Integer(), nullable=True),
    sa.Column('piece_id', sa.Integer(), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('cree_par', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['client_id'], ['clients.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['cree_par'], ['utilisateurs.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['entrepot_id'], ['entrepots.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['fournisseur_id'], ['fournisseurs.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['piece_id'], ['pieces.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('entreprise_id', 'numero', name='uq_commande_numero')
    )
    with op.batch_alter_table('commandes', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_commandes_client_id'), ['client_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_commandes_entreprise_id'), ['entreprise_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_commandes_fournisseur_id'), ['fournisseur_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_commandes_id'), ['id'], unique=False)
        batch_op.create_index(batch_op.f('ix_commandes_sens'), ['sens'], unique=False)
        batch_op.create_index(batch_op.f('ix_commandes_statut'), ['statut'], unique=False)

    op.create_table('encaissements',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entreprise_id', sa.Integer(), nullable=False),
    sa.Column('piece_id', sa.Integer(), nullable=False),
    sa.Column('montant', sa.Numeric(precision=16, scale=4), nullable=False),
    sa.Column('mode', sa.Enum('ESPECES', 'CARTE', 'VIREMENT', 'MOBILE_MONEY', 'CHEQUE', 'AUTRE', name='mode_paiement'), nullable=False),
    sa.Column('reference', sa.String(length=120), nullable=True),
    sa.Column('date_paiement', sa.Date(), nullable=False),
    sa.Column('note', sa.String(length=255), nullable=True),
    sa.Column('annule', sa.Boolean(), nullable=False),
    sa.Column('avoir_piece_id', sa.Integer(), nullable=True),
    sa.Column('utilisateur_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['avoir_piece_id'], ['pieces.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['piece_id'], ['pieces.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['utilisateur_id'], ['utilisateurs.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('encaissements', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_encaissements_entreprise_id'), ['entreprise_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_encaissements_id'), ['id'], unique=False)
        batch_op.create_index(batch_op.f('ix_encaissements_piece_id'), ['piece_id'], unique=False)

    op.create_table('lignes_piece',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('piece_id', sa.Integer(), nullable=False),
    sa.Column('produit_id', sa.Integer(), nullable=True),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('designation', sa.String(length=255), nullable=False),
    sa.Column('quantite', sa.Numeric(precision=14, scale=3), nullable=False),
    sa.Column('unite', sa.String(length=30), nullable=True),
    sa.Column('prix_unitaire', sa.Numeric(precision=16, scale=4), nullable=False),
    sa.Column('remise_pct', sa.Numeric(precision=5, scale=2), nullable=False),
    sa.Column('tva_taux', sa.Numeric(precision=5, scale=2), nullable=False),
    sa.Column('cout_unitaire', sa.Numeric(precision=16, scale=4), nullable=False),
    sa.Column('total_ht', sa.Numeric(precision=16, scale=4), nullable=False),
    sa.Column('total_tva', sa.Numeric(precision=16, scale=4), nullable=False),
    sa.Column('total_ttc', sa.Numeric(precision=16, scale=4), nullable=False),
    sa.ForeignKeyConstraint(['piece_id'], ['pieces.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['produit_id'], ['produits.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('lignes_piece', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_lignes_piece_id'), ['id'], unique=False)
        batch_op.create_index(batch_op.f('ix_lignes_piece_piece_id'), ['piece_id'], unique=False)

    op.create_table('messages_whatsapp',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entreprise_id', sa.Integer(), nullable=False),
    sa.Column('piece_id', sa.Integer(), nullable=True),
    sa.Column('utilisateur_id', sa.Integer(), nullable=True),
    sa.Column('destinataire', sa.String(length=20), nullable=False),
    sa.Column('genre', sa.String(length=10), nullable=False),
    sa.Column('mode', sa.String(length=10), nullable=False),
    sa.Column('wamid', sa.String(length=160), nullable=True),
    sa.Column('statut', sa.String(length=10), nullable=False),
    sa.Column('erreur', sa.String(length=255), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['piece_id'], ['pieces.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['utilisateur_id'], ['utilisateurs.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('messages_whatsapp', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_messages_whatsapp_entreprise_id'), ['entreprise_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_messages_whatsapp_piece_id'), ['piece_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_messages_whatsapp_wamid'), ['wamid'], unique=True)

    op.create_table('mouvements_stock',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entreprise_id', sa.Integer(), nullable=False),
    sa.Column('produit_id', sa.Integer(), nullable=False),
    sa.Column('delta', sa.Numeric(precision=14, scale=3), nullable=False),
    sa.Column('stock_apres', sa.Numeric(precision=14, scale=3), nullable=False),
    sa.Column('motif', sa.Enum('INITIAL', 'ACHAT', 'VENTE', 'RETOUR', 'AJUSTEMENT', 'INVENTAIRE', 'ANNULATION', name='motif_stock'), nullable=False),
    sa.Column('piece_id', sa.Integer(), nullable=True),
    sa.Column('note', sa.String(length=255), nullable=True),
    sa.Column('entrepot_id', sa.Integer(), nullable=True),
    sa.Column('utilisateur_id', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['entrepot_id'], ['entrepots.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['piece_id'], ['pieces.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['produit_id'], ['produits.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['utilisateur_id'], ['utilisateurs.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('mouvements_stock', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_mouvements_stock_entreprise_id'), ['entreprise_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_mouvements_stock_id'), ['id'], unique=False)
        batch_op.create_index(batch_op.f('ix_mouvements_stock_produit_id'), ['produit_id'], unique=False)

    op.create_table('operations_agricoles',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entreprise_id', sa.Integer(), nullable=False),
    sa.Column('culture_id', sa.Integer(), nullable=False),
    sa.Column('type_operation', sa.String(length=20), nullable=False),
    sa.Column('date_operation', sa.Date(), nullable=False),
    sa.Column('description', sa.String(length=255), nullable=True),
    sa.Column('produit_id', sa.Integer(), nullable=True),
    sa.Column('quantite', sa.Numeric(precision=14, scale=3), nullable=True),
    sa.Column('entrepot_id', sa.Integer(), nullable=True),
    sa.Column('cout_intrants', sa.Numeric(precision=16, scale=4), nullable=False),
    sa.Column('cout_autres', sa.Numeric(precision=16, scale=4), nullable=False),
    sa.Column('cree_par', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['cree_par'], ['utilisateurs.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['culture_id'], ['cultures.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['entrepot_id'], ['entrepots.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['produit_id'], ['produits.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('operations_agricoles', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_operations_agricoles_culture_id'), ['culture_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_operations_agricoles_entreprise_id'), ['entreprise_id'], unique=False)

    op.create_table('recoltes',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('entreprise_id', sa.Integer(), nullable=False),
    sa.Column('culture_id', sa.Integer(), nullable=False),
    sa.Column('lot', sa.String(length=40), nullable=False),
    sa.Column('date_recolte', sa.Date(), nullable=False),
    sa.Column('quantite', sa.Numeric(precision=14, scale=3), nullable=False),
    sa.Column('perte', sa.Numeric(precision=14, scale=3), nullable=False),
    sa.Column('unite', sa.String(length=30), nullable=True),
    sa.Column('qualite', sa.String(length=60), nullable=True),
    sa.Column('entrepot_id', sa.Integer(), nullable=True),
    sa.Column('stocke', sa.Boolean(), nullable=False),
    sa.Column('notes', sa.String(length=255), nullable=True),
    sa.Column('cree_par', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['cree_par'], ['utilisateurs.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['culture_id'], ['cultures.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['entrepot_id'], ['entrepots.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['entreprise_id'], ['entreprises.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('entreprise_id', 'lot', name='uq_recolte_lot')
    )
    with op.batch_alter_table('recoltes', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_recoltes_culture_id'), ['culture_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_recoltes_entreprise_id'), ['entreprise_id'], unique=False)

    op.create_table('lignes_commande',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('commande_id', sa.Integer(), nullable=False),
    sa.Column('produit_id', sa.Integer(), nullable=True),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('designation', sa.String(length=255), nullable=False),
    sa.Column('quantite', sa.Numeric(precision=14, scale=3), nullable=False),
    sa.Column('quantite_traitee', sa.Numeric(precision=14, scale=3), nullable=False),
    sa.Column('unite', sa.String(length=30), nullable=True),
    sa.Column('prix_unitaire', sa.Numeric(precision=16, scale=4), nullable=False),
    sa.Column('remise_pct', sa.Numeric(precision=5, scale=2), nullable=False),
    sa.Column('tva_taux', sa.Numeric(precision=5, scale=2), nullable=False),
    sa.Column('total_ht', sa.Numeric(precision=16, scale=4), nullable=False),
    sa.Column('total_tva', sa.Numeric(precision=16, scale=4), nullable=False),
    sa.Column('total_ttc', sa.Numeric(precision=16, scale=4), nullable=False),
    sa.ForeignKeyConstraint(['commande_id'], ['commandes.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['produit_id'], ['produits.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('lignes_commande', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_lignes_commande_commande_id'), ['commande_id'], unique=False)



def downgrade() -> None:
    raise RuntimeError("Le socle ne se rétrograde pas (cela supprimerait toutes les données) : restaurez une sauvegarde.")
