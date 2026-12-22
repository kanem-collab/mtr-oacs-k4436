import { Breadcrumb } from "antd";
import type { MouseEvent } from "react";
import { Link } from "react-router-dom";

/** One step of the trail: a name, and where it leads unless it is a menu group or this page. */
export type Crumb = string | { name: string; to: string };

/** Runs a move to another page, or asks first; for pages that can hold unsaved work. */
type Leave = (to: string) => void;

/** The trail to a page, "OACS / Station Trends", for a Breadcrumb or a PageContainer header. */
export function crumbs(trail: Crumb[], leave?: Leave) {
  const steps: Crumb[] = [{ name: "OACS", to: "/" }, ...trail];
  return {
    items: steps.map((step) => {
      if (typeof step === "string") return { title: step };
      const onClick = (e: MouseEvent) => {
        // A click that opens a new tab leaves this page as it is.
        if (!leave || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
        e.preventDefault();
        leave(step.to);
      };
      return {
        title: (
          <Link to={step.to} onClick={onClick}>
            {step.name}
          </Link>
        ),
      };
    }),
  };
}

/** The trail above a page's title. */
export function PageCrumbs({ trail, leave }: { trail: Crumb[]; leave?: Leave }) {
  return <Breadcrumb {...crumbs(trail, leave)} style={{ marginBottom: 12 }} />;
}
