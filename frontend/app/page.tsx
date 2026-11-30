// agy: màn hình chính theo docs/tasks/agy-frontend.md (mic, transcript, chip, kết quả, mẫu bị loại, re-check).
export default function HomePage() {
  return (
    <section className="rounded-2xl bg-white p-5 shadow-sm">
      <h1 className="text-xl font-bold">SaleAI</h1>
      <p className="mt-2 text-slate-600">Nói điều bạn cần mua, SaleAI kiểm tra size, tổng tiền cả ship và hạn giao giúp bạn.</p>
    </section>
  );
}
