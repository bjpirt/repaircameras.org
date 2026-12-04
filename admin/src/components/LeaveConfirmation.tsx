import type { Blocker } from "react-router";

// Asks before leaving an editor with changes that aren't saved to the draft
export default function LeaveConfirmation({ blocker }: { blocker: Blocker }) {
  if (blocker.state !== "blocked") return null;

  return (
    <div className="confirm-overlay">
      <div className="confirm-dialog" role="alertdialog" aria-label="Leave without saving?">
        <p>You have changes that aren't saved to your draft. Leave anyway?</p>
        <div className="confirm-actions">
          <button className="btn-secondary" onClick={() => blocker.reset()}>
            Stay
          </button>
          <button className="btn-danger" onClick={() => blocker.proceed()}>
            Leave
          </button>
        </div>
      </div>
    </div>
  );
}
