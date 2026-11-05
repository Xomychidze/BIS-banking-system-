import { useState } from "react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { StatusBadge, type KycStatus } from "./StatusBadge";

type Application = {
  id: string;
  name: string;
  email: string;
  submittedAt: string;
  status: KycStatus;
};

const initial: Application[] = [
  { id: "1", name: "Аружан Сейткали", email: "aruzhan@example.com", submittedAt: "2026-11-04", status: "pending" },
  { id: "2", name: "Данияр Ахметов", email: "daniyar@example.com", submittedAt: "2026-11-03", status: "pending" },
  { id: "3", name: "Айгерим Нурлан", email: "aigerim@example.com", submittedAt: "2026-11-02", status: "approved" },
  { id: "4", name: "Ерлан Бекмуратов", email: "erlan@example.com", submittedAt: "2026-11-01", status: "rejected" },
];

function StatCard({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-lg border border-border bg-card p-4">
      <p className="text-sm text-muted-foreground">{label}</p>
      <p className="mt-1 text-2xl font-semibold">{value}</p>
    </div>
  );
}

export function KycQueuePage() {
  const [items, setItems] = useState<Application[]>(initial);
  const [selected, setSelected] = useState<Application | null>(null);

  const count = (s: KycStatus) => items.filter((i) => i.status === s).length;

  const decide = (status: KycStatus) => {
    if (!selected) return;
    setItems((prev) =>
      prev.map((i) => (i.id === selected.id ? { ...i, status } : i)),
    );
    setSelected(null);
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Очередь KYC</h1>
        <p className="text-sm text-muted-foreground">
          Заявки клиентов на проверку личности
        </p>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <StatCard label="На проверке" value={count("pending")} />
        <StatCard label="Одобрено" value={count("approved")} />
        <StatCard label="Отклонено" value={count("rejected")} />
      </div>

      <div className="overflow-x-auto rounded-lg border border-border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Клиент</TableHead>
              <TableHead>Дата</TableHead>
              <TableHead>Статус</TableHead>
              <TableHead className="text-right">Действие</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {items.length === 0 && (
              <TableRow>
                <TableCell colSpan={4} className="py-8 text-center text-muted-foreground">
                  Заявок нет
                </TableCell>
              </TableRow>
            )}
            {items.map((i) => (
              <TableRow key={i.id}>
                <TableCell>
                  <div className="font-medium">{i.name}</div>
                  <div className="text-xs text-muted-foreground">{i.email}</div>
                </TableCell>
                <TableCell className="whitespace-nowrap">{i.submittedAt}</TableCell>
                <TableCell>
                  <StatusBadge status={i.status} />
                </TableCell>
                <TableCell className="text-right">
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={i.status !== "pending"}
                    onClick={() => setSelected(i)}
                  >
                    Рассмотреть
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>

      <Dialog open={selected !== null} onOpenChange={(o) => !o && setSelected(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{selected?.name}</DialogTitle>
            <DialogDescription>
              {selected?.email}. Заявка подана {selected?.submittedAt}.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter className="gap-2">
            <Button variant="destructive" onClick={() => decide("rejected")}>
              Отклонить
            </Button>
            <Button onClick={() => decide("approved")}>Одобрить</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}