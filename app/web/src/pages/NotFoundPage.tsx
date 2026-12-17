import { Link } from "react-router-dom";
import { Compass } from "lucide-react";
import { EmptyState, PageHeader } from "@/components";
import { Button } from "@/components/ui/button";

export default function NotFoundPage() {
  return (
    <>
      <PageHeader title="Page not found" />
      <EmptyState
        icon={Compass}
        title="There is no page at this address"
        description="Use the sidebar to pick a section."
        action={
          <Button asChild variant="outline">
            <Link to="/">Go to overview</Link>
          </Button>
        }
      />
    </>
  );
}
