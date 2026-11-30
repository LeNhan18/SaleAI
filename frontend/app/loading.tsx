import { LoadingState } from "@/components/LoadingState";

export default function AppLoading() {
  return (
    <div className="py-4">
      <LoadingState title="Đang tải SaleAI…" />
    </div>
  );
}
