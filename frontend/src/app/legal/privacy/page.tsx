import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Politique de confidentialité | AMAZER",
  description: "Comment AMAZER collecte, utilise et protège vos données personnelles.",
  alternates: { canonical: "/legal/privacy" },
};

export default function PrivacyPolicyPage() {
  return (
    <section className="mx-auto w-full max-w-4xl px-gutter pb-16 pt-4">
      <article className="rounded-card border border-border bg-card p-6">
        <h1 className="text-3xl font-semibold text-ink-900">Politique de confidentialité</h1>
        <p className="mt-3 text-sm text-ink-600">Dernière mise à jour : 22/10/2026</p>

        <div className="mt-6 space-y-4 text-sm text-ink-700">
          <p>
            AMAZER collecte uniquement les données nécessaires au service : création de compte, commandes, paiements,
            livraison, support et prévention de la fraude.
          </p>
          <h2 className="pt-2 text-base font-semibold text-ink-900">Données traitées</h2>
          <p>
            Nom, e-mail et/ou numéro WhatsApp, pays et région, adresses et téléphone de livraison, historique de commandes,
            informations vendeur et données techniques de sécurité (journaux).
          </p>
          <h2 className="pt-2 text-base font-semibold text-ink-900">Notifications</h2>
          <p>
            Les notifications du site (commandes, paiements, messages, livraisons) sont aussi envoyées par e-mail. Vous
            pouvez couper ce canal à tout moment dans votre « Tableau de bord ».
          </p>
          <h2 className="pt-2 text-base font-semibold text-ink-900">Partage</h2>
          <p>
            Vos données ne sont jamais revendues. Le livreur qui prend votre commande voit votre nom, votre téléphone et
            votre adresse de livraison ; la boutique voit votre nom et le contenu de la commande (un restaurant voit aussi le téléphone et l&apos;adresse de livraison). Pour une réservation, l&apos;hôtel ou le
            transporteur voit votre nom, votre téléphone, vos dates et le nombre de personnes. Rien d&apos;autre n&apos;est
            partagé.
          </p>
          <h2 className="pt-2 text-base font-semibold text-ink-900">Avis</h2>
          <p>
            Un avis que vous publiez sur un établissement apparaît avec votre prénom et l&apos;initiale de votre nom,
            jamais votre nom complet, votre e-mail ou votre téléphone. Il en va de même pour un avis sur un produit. Sur la
            page « Avis », votre avis apparaît avec le nom que vous saisissez ; votre e-mail n&apos;est jamais affiché.
          </p>
          <h2 className="pt-2 text-base font-semibold text-ink-900">Sécurité et prévention de la fraude</h2>
          <p>
            Pour protéger le programme d&apos;affiliation et les paiements (auto-parrainage, faux comptes), l&apos;application
            crée un identifiant d&apos;appareil anonyme et aléatoire. AMAZER n&apos;en conserve, comme pour l&apos;adresse de
            connexion, qu&apos;une empreinte chiffrée qui ne permet pas de retrouver la valeur d&apos;origine.
          </p>
          <h2 className="pt-2 text-base font-semibold text-ink-900">Statistiques des vitrines</h2>
          <p>
            Les visites des pages des établissements et les clics sur « Appeler », « WhatsApp », « Itinéraire » ou « Commander du gaz » sont comptés de façon
            anonyme (un simple nombre par jour) pour donner des statistiques aux vendeurs. Aucune information sur vous
            n&apos;est transmise à l&apos;établissement.
          </p>
          <h2 className="pt-2 text-base font-semibold text-ink-900">Caméra</h2>
          <p>
            La caméra n&apos;est demandée que pour scanner un code-barres, le QR code d&apos;un reçu ou d&apos;un billet, ou
            pour photographier un produit. Elle n&apos;est pas nécessaire pour les autres fonctions.
          </p>
          <h2 className="pt-2 text-base font-semibold text-ink-900">Suppression</h2>
          <p>
            Vous pouvez supprimer votre compte depuis votre « Tableau de bord ». Les informations d&apos;identification sont alors
            effacées ou anonymisées. Certaines données peuvent être conservées de façon limitée lorsque la sécurité, la
            prévention de la fraude ou la loi l&apos;exigent.
          </p>
          <p>Contact : amazer.niger2@gmail.com</p>
        </div>
      </article>
    </section>
  );
}
