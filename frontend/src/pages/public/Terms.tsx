import { Link } from "react-router-dom";
import { PARTNER_EMAIL, PageHero, PublicPage } from "@/components/landing/Site";

// Keep this page in step with CURRENT_TERMS_VERSION in backend/app/services/terms.py.
// It should be reviewed by someone who knows Zimbabwe's Cyber and Data Protection Act before launch.
export const TERMS_VERSION = "2026-12-30";
const LAST_UPDATED = "30 December 2026";

type Section = {
  title: string;
  paragraphs?: string[];
  items?: string[];
};

const SECTIONS: Section[] = [
  {
    title: "These terms",
    paragraphs: [
      `These terms of service apply when you use V-Vet on WhatsApp or at vvet.org. Version ${TERMS_VERSION}. By agreeing, you accept this version. If we change the terms, we will ask you to agree again.`,
    ],
  },
  {
    title: "What V-Vet does",
    paragraphs: [
      "V-Vet helps farmers in Zimbabwe keep records about their animals and get a sick animal checked. A vet reviews cases that need it. V-Vet does not replace a vet visit, and it does not give medicine or doses.",
    ],
  },
  {
    title: "Your information",
    paragraphs: [
      "To provide the service, V-Vet stores your details and your animals' records. That includes your name, phone number, district, messages, photos, and records such as births, deaths and illnesses.",
      `You can ask us to delete this information at any time by emailing ${PARTNER_EMAIL}. More detail is in the privacy notice.`,
    ],
  },
  {
    title: "Using V-Vet",
    items: [
      "Give information that is true, as far as you know it.",
      "Use V-Vet for your own animals, or animals you look after.",
      "Contact a local vet officer straight away if an animal cannot stand or is struggling to breathe.",
    ],
  },
  {
    title: "Changes",
    paragraphs: [
      "If these terms change, we will update this page, the version above, and the date below. Farmers on WhatsApp will be asked to agree to the new version.",
    ],
  },
];

export default function Terms() {
  return (
    <PublicPage>
      <PageHero
        title="Terms of service"
        lead="The rules for using V-Vet, and what you agree to when you join."
      />
      <section className="px-4 py-16 sm:px-6 md:py-24">
        <div className="mx-auto max-w-[720px] space-y-12">
          {SECTIONS.map((section) => (
            <div key={section.title}>
              <h2 className="font-display text-[1.5rem] font-semibold leading-tight tracking-[-0.01em] text-landing-ink sm:text-[1.75rem]">
                {section.title}
              </h2>
              {section.paragraphs?.map((paragraph) => (
                <p key={paragraph} className="mt-3 text-[16px] leading-relaxed text-landing-muted">
                  {paragraph}
                </p>
              ))}
              {section.items && (
                <ul className="mt-3 list-disc space-y-2 pl-5 text-[16px] leading-relaxed text-landing-muted marker:text-landing-pine">
                  {section.items.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              )}
            </div>
          ))}
          <p className="text-[16px] leading-relaxed text-landing-muted">
            Read the{" "}
            <Link to="/privacy" className="font-medium text-landing-pine underline decoration-landing-line underline-offset-4 hover:decoration-landing-pine">
              privacy notice
            </Link>
            .
          </p>
          <p className="border-t border-landing-line pt-6 text-sm text-landing-muted">
            Version {TERMS_VERSION}. Last updated {LAST_UPDATED}.
          </p>
        </div>
      </section>
    </PublicPage>
  );
}
