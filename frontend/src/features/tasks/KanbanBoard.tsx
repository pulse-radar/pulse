import {
  closestCenter,
  DndContext,
  DragOverlay,
  KeyboardSensor,
  MouseSensor,
  pointerWithin,
  rectIntersection,
  TouchSensor,
  useDroppable,
  useSensor,
  useSensors,
  type CollisionDetection,
  type DragEndEvent,
  type DragStartEvent,
} from "@dnd-kit/core";
import {
  SortableContext,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
} from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { GripVertical, Plus } from "lucide-react";
import { useMemo, useState } from "react";

import { wentToApproval } from "@/features/approvals/api";
import { ApiError } from "@/shared/lib/api-client";
import { cn } from "@/shared/lib/cn";
import { Button, useToast } from "@/shared/ui";

import { useCreateTask, useMoveTask } from "./api";
import { TaskCard } from "./TaskCard";
import type { TaskItem, TaskStatus } from "./types";

interface KanbanColumnMeta {
  id: TaskStatus;
  title: string;
  accent: string;
}

const KANBAN_COLUMNS: KanbanColumnMeta[] = [
  { id: "TODO", title: "A fazer", accent: "bg-[var(--text-muted)]" },
  { id: "IN_PROGRESS", title: "Em andamento", accent: "bg-[var(--accent-primary)]" },
  { id: "IN_REVIEW", title: "Em revisão", accent: "bg-[var(--state-tomorrow-fg)]" },
  { id: "BLOCKED", title: "Bloqueada", accent: "bg-[var(--state-overdue-fg)]" },
  { id: "DONE", title: "Concluída", accent: "bg-[var(--state-completed-fg)]" },
];

const COLUMN_PREFIX = "column-";

/**
 * 1) The column under the pointer decides the target (columns have very different heights,
 *    so corner-distance strategies picked cards of neighbouring columns);
 * 2) inside that column, the closest card decides the position;
 * 3) empty column / below the last card -> the column itself (append).
 */
export const kanbanCollision: CollisionDetection = (args) => {
  const pointerHits = pointerWithin(args);
  const hits = pointerHits.length > 0 ? pointerHits : rectIntersection(args);
  const columnHit = hits.find((h) => String(h.id).startsWith(COLUMN_PREFIX));
  if (!columnHit) return hits;
  const status = String(columnHit.id).slice(COLUMN_PREFIX.length);
  const cardsInColumn = args.droppableContainers.filter(
    (c) => !String(c.id).startsWith(COLUMN_PREFIX) && c.data.current?.status === status,
  );
  const cardHit = pointerHits.find((h) => !String(h.id).startsWith(COLUMN_PREFIX));
  if (cardHit && cardsInColumn.some((c) => c.id === cardHit.id)) return [cardHit];
  if (cardsInColumn.length === 0) return [columnHit];
  const pointerY = args.pointerCoordinates?.y;
  const lastCard = cardsInColumn
    .map((c) => args.droppableRects.get(c.id))
    .filter((r): r is NonNullable<typeof r> => Boolean(r))
    .reduce((max, r) => Math.max(max, r.bottom), -Infinity);
  if (pointerY !== undefined && pointerY > lastCard) return [columnHit];
  return closestCenter({ ...args, droppableContainers: cardsInColumn });
};

interface SortableKanbanCardProps {
  task: TaskItem;
  onSelect: (task: TaskItem) => void;
  disabled?: boolean;
}

function SortableKanbanCard({ task, onSelect, disabled }: SortableKanbanCardProps) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({
    id: task.id,
    data: { status: task.status, task },
    disabled,
  });

  const style = {
    transform: CSS.Transform.toString(transform),
    transition,
  };

  return (
    <div
      ref={setNodeRef}
      style={style}
      // The whole card drags: mouse after 6px, finger after a short press (a swipe still scrolls).
      onMouseDown={disabled ? undefined : (listeners?.onMouseDown as React.MouseEventHandler | undefined)}
      onTouchStart={disabled ? undefined : (listeners?.onTouchStart as React.TouchEventHandler | undefined)}
      className={cn(
        "relative group/drag touch-manipulation [-webkit-touch-callout:none]",
        !disabled && "cursor-grab active:cursor-grabbing",
        isDragging && "opacity-40",
      )}
    >
      {!disabled && (
        <button
          type="button"
          {...attributes}
          onKeyDown={listeners?.onKeyDown as React.KeyboardEventHandler | undefined}
          aria-label={`Arrastar tarefa ${task.title}`}
          onClick={(e) => e.stopPropagation()}
          className="absolute right-2 top-2 z-10 rounded p-1 text-[var(--text-muted)] opacity-0 transition-opacity hover:bg-[var(--bg-surface-muted)] hover:text-[var(--text-primary)] group-hover/drag:opacity-100 focus:opacity-100 cursor-grab active:cursor-grabbing"
        >
          <GripVertical className="h-3.5 w-3.5" aria-hidden="true" />
        </button>
      )}
      <TaskCard task={task} onSelect={onSelect} hideStatusBadge className="pr-8" />
    </div>
  );
}

interface KanbanColumnProps {
  column: KanbanColumnMeta;
  tasks: TaskItem[];
  onSelectTask: (task: TaskItem) => void;
  defaultProjectId?: string;
  canWrite: boolean;
  /** false on the phone view: cards are not draggable there (change status inside the task). */
  draggable?: boolean;
}

function KanbanColumn({
  column,
  tasks,
  onSelectTask,
  defaultProjectId,
  canWrite,
  draggable = true,
}: KanbanColumnProps) {
  const { setNodeRef, isOver } = useDroppable({
    id: `column-${column.id}`,
    data: { status: column.id },
  });

  const [adding, setAdding] = useState(false);
  const [quickTitle, setQuickTitle] = useState("");
  const createTask = useCreateTask();
  const { toast } = useToast();

  const handleQuickCreate = (e: React.FormEvent) => {
    e.preventDefault();
    const title = quickTitle.trim();
    if (title.length < 2) return;
    createTask.mutate(
      {
        title,
        status: column.id,
        priority: "MEDIUM",
        project_id: defaultProjectId || null,
      },
      {
        onSuccess: () => {
          setQuickTitle("");
          setAdding(false);
          toast({ type: "success", title: "Tarefa criada", description: title });
        },
        onError: (err) => {
          toast({
            type: "error",
            title: "Erro ao criar tarefa",
            description: err instanceof ApiError ? err.message : "Tente novamente.",
          });
        },
      },
    );
  };

  return (
    <section
      ref={setNodeRef}
      aria-label={`Coluna ${column.title}`}
      className={cn(
        "pulse-glass relative flex min-h-[420px] min-w-[290px] flex-1 flex-col overflow-hidden rounded-[var(--radius-lg)] border p-3 transition-all duration-200",
        "border-[var(--border-subtle)]",
        isOver && "scale-[1.01] border-[var(--accent-primary)] shadow-[var(--accent-glow)]",
      )}
    >
      <span aria-hidden="true" className={cn("absolute inset-x-0 top-0 h-[2px] opacity-80", column.accent)} />
      <header className="mb-3 flex items-center justify-between gap-2 px-1 pt-1">
        <div className="flex items-center gap-2">
          <span className={cn("h-2.5 w-2.5 rounded-full shadow-[0_0_10px_currentColor]", column.accent)} aria-hidden="true" />
          <h2 className="text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
            {column.title}
          </h2>
          <span className="rounded-full bg-[var(--bg-surface)] px-2 py-0.5 font-mono text-[11px] font-semibold text-[var(--text-muted)] border border-[var(--border-subtle)]">
            {tasks.length}
          </span>
        </div>

        {canWrite && (
          <button
            type="button"
            onClick={() => setAdding((v) => !v)}
            aria-label={`Nova tarefa em ${column.title}`}
            className="rounded-[var(--radius-sm)] p-1 text-[var(--text-muted)] hover:bg-[var(--bg-surface)] hover:text-[var(--text-primary)] transition-colors cursor-pointer"
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
          </button>
        )}
      </header>

      {adding && (
        <form onSubmit={handleQuickCreate} className="mb-2.5 space-y-2 rounded-[var(--radius-md)] border border-[var(--border-default)] bg-[var(--bg-surface)] p-2.5">
          <input
            type="text"
            value={quickTitle}
            onChange={(e) => setQuickTitle(e.target.value)}
            placeholder="Título da tarefa..."
            autoFocus
            className="w-full bg-transparent text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none"
          />
          <div className="flex items-center justify-end gap-1.5">
            <Button
              type="button"
              size="sm"
              variant="ghost"
              onClick={() => {
                setAdding(false);
                setQuickTitle("");
              }}
            >
              Cancelar
            </Button>
            <Button type="submit" size="sm" loading={createTask.isPending} disabled={quickTitle.trim().length < 2}>
              Adicionar
            </Button>
          </div>
        </form>
      )}

      <SortableContext items={tasks.map((t) => t.id)} strategy={verticalListSortingStrategy}>
        <div className="flex flex-1 flex-col gap-2.5">
          {tasks.map((task) => (
            <SortableKanbanCard
              key={task.id}
              task={task}
              onSelect={onSelectTask}
              disabled={!canWrite || !draggable}
            />
          ))}
          {tasks.length === 0 && !adding && (
            <div className="flex flex-1 items-center justify-center rounded-[var(--radius-md)] border border-dashed border-[var(--border-subtle)] p-4 text-center text-xs text-[var(--text-muted)]">
              Arraste uma tarefa para cá
            </div>
          )}
        </div>
      </SortableContext>
    </section>
  );
}

export interface KanbanBoardProps {
  tasks: TaskItem[];
  onSelectTask: (task: TaskItem) => void;
  defaultProjectId?: string;
  canWrite?: boolean;
}

export function KanbanBoard({
  tasks,
  onSelectTask,
  defaultProjectId,
  canWrite = true,
}: KanbanBoardProps) {
  const [activeId, setActiveId] = useState<string | null>(null);
  const [mobileColumn, setMobileColumn] = useState<TaskStatus>("TODO");
  const moveTask = useMoveTask();
  const { toast } = useToast();

  const sensors = useSensors(
    useSensor(MouseSensor, { activationConstraint: { distance: 6 } }),
    useSensor(TouchSensor, { activationConstraint: { delay: 250, tolerance: 8 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );

  const grouped = useMemo(() => {
    const map: Record<TaskStatus, TaskItem[]> = {
      TODO: [],
      IN_PROGRESS: [],
      IN_REVIEW: [],
      BLOCKED: [],
      DONE: [],
      CANCELLED: [],
    };
    for (const task of tasks) {
      if (map[task.status]) {
        map[task.status].push(task);
      }
    }
    for (const col of Object.keys(map) as TaskStatus[]) {
      map[col].sort((a, b) => a.position - b.position);
    }
    return map;
  }, [tasks]);

  const activeTask = useMemo(
    () => (activeId ? tasks.find((t) => t.id === activeId) ?? null : null),
    [activeId, tasks],
  );

  const handleDragStart = (event: DragStartEvent) => {
    setActiveId(String(event.active.id));
  };

  const handleDragEnd = (event: DragEndEvent) => {
    setActiveId(null);
    const { active, over } = event;
    if (!over || !canWrite) return;

    const draggedTask = tasks.find((t) => t.id === String(active.id));
    if (!draggedTask) return;

    const overId = String(over.id);
    let targetStatus: TaskStatus = draggedTask.status;
    let targetPosition = 0;

    if (overId.startsWith(COLUMN_PREFIX)) {
      targetStatus = overId.slice(COLUMN_PREFIX.length) as TaskStatus;
      targetPosition = grouped[targetStatus].filter((t) => t.id !== draggedTask.id).length;
    } else {
      const overTask = tasks.find((t) => t.id === overId);
      if (!overTask) return;
      targetStatus = overTask.status;
      const colTasks = grouped[targetStatus];
      const overIndex = colTasks.findIndex((t) => t.id === overTask.id);
      targetPosition = overIndex >= 0 ? overIndex : colTasks.length;
    }

    const currentIndex = grouped[draggedTask.status].findIndex((t) => t.id === draggedTask.id);
    if (draggedTask.status === targetStatus && currentIndex === targetPosition) {
      return;
    }

    moveTask.mutate(
      {
        taskId: draggedTask.id,
        payload: {
          status: targetStatus,
          position: targetPosition,
          expected_version: draggedTask.version,
        },
      },
      {
        onSuccess: (updated) => {
          if (wentToApproval(draggedTask, updated)) {
            toast({ type: "success", title: "Enviada para aprovação do gestor", description: draggedTask.title });
          }
        },
        onError: (err) => {
          const message =
            err instanceof ApiError
              ? err.message
              : "Não foi possível mover a tarefa.";
          toast({
            type: "error",
            title: "Movimentação bloqueada",
            description: message,
          });
        },
      },
    );
  };

  return (
    <div>
      {/* Mobile column switcher */}
      <div className="mb-3 flex gap-1.5 overflow-x-auto pb-1 md:hidden">
        {KANBAN_COLUMNS.map((col) => {
          const active = mobileColumn === col.id;
          return (
            <button
              key={col.id}
              type="button"
              onClick={() => setMobileColumn(col.id)}
              className={cn(
                "inline-flex shrink-0 items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer",
                active
                  ? "border-[var(--accent-primary)] bg-[var(--accent-primary-subtle)] text-[var(--accent-primary)]"
                  : "border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)]",
              )}
            >
              <span className={cn("h-2 w-2 rounded-full", col.accent)} />
              {col.title}
              <span className="font-mono text-[11px] opacity-80">
                {grouped[col.id].length}
              </span>
            </button>
          );
        })}
      </div>

      {/* Mobile single-column view */}
      <div className="md:hidden">
        {KANBAN_COLUMNS.filter((c) => c.id === mobileColumn).map((col) => (
          <KanbanColumn
            key={col.id}
            column={col}
            tasks={grouped[col.id]}
            onSelectTask={onSelectTask}
            defaultProjectId={defaultProjectId}
            canWrite={canWrite}
            draggable={false}
          />
        ))}
      </div>

      {/* Desktop/Tablet 5-column DnD board */}
      <div className="hidden md:block">
        <DndContext
          sensors={sensors}
          collisionDetection={kanbanCollision}
          onDragStart={handleDragStart}
          onDragEnd={handleDragEnd}
        >
          <div className="flex gap-3.5 overflow-x-auto pb-4">
            {KANBAN_COLUMNS.map((col) => (
              <KanbanColumn
                key={col.id}
                column={col}
                tasks={grouped[col.id]}
                onSelectTask={onSelectTask}
                defaultProjectId={defaultProjectId}
                canWrite={canWrite}
              />
            ))}
          </div>

          <DragOverlay>
            {activeTask ? (
              <div className="w-[290px] rotate-1 opacity-95 shadow-[var(--shadow-lg)]">
                <TaskCard task={activeTask} hideStatusBadge />
              </div>
            ) : null}
          </DragOverlay>
        </DndContext>
      </div>
    </div>
  );
}

