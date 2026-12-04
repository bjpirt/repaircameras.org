import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { config } from "../config";
import { useSession } from "../session";
import {
  commitToBranch,
  createPullRequest,
  listBranchCommits,
  upstreamSource,
  type ContentSource,
  type FileChange,
  type PullRequestResult,
} from "../services/github";
import { forgetDraft, loadDraft, storeDraft, type Draft } from "./draftStorage";
import { newDraftBranchName } from "./draftSummary";

// A draft collects a contributor's changes across any number of pages on one
// branch, which they submit as a single pull request.

export interface DraftContextValue {
  draft: Draft | null;
  // Where editors read pages from: the draft branch once there is one, so
  // they show changes saved earlier in the draft
  source: ContentSource;
  // Messages of the changes saved to the draft, oldest first
  commitMessages: string[];
  progress: string | null;
  // An editor has changes it hasn't saved to the draft yet
  hasUnsavedEdits: boolean;
  setHasUnsavedEdits: (unsaved: boolean) => void;
  // The pull request opened from the last submitted draft
  submitted: PullRequestResult | null;
  dismissSubmitted: () => void;
  saveChanges: (changes: FileChange[], message: string) => Promise<void>;
  submit: (title: string, body: string) => Promise<PullRequestResult>;
  discard: () => void;
}

const DraftContext = createContext<DraftContextValue | null>(null);

export function DraftProvider({ children }: { children: ReactNode }) {
  const { token, username } = useSession();
  const [draft, setDraft] = useState<Draft | null>(() => loadDraft(username));
  const [commitMessages, setCommitMessages] = useState<string[]>([]);
  const [progress, setProgress] = useState<string | null>(null);
  const [hasUnsavedEdits, setHasUnsavedEdits] = useState(false);
  const [submitted, setSubmitted] = useState<PullRequestResult | null>(null);

  const clearDraft = useCallback(() => {
    forgetDraft(username);
    setDraft(null);
    setCommitMessages([]);
  }, [username]);

  // Load the changes in a draft remembered from an earlier visit. Its branch
  // may have gone since (e.g. deleted after its pull request merged). This
  // runs once: changes saved during the visit are recorded as they're made.
  useEffect(() => {
    const remembered = loadDraft(username);
    if (!remembered) return;
    let cancelled = false;

    listBranchCommits(token, remembered.forkOwner, remembered.branchName)
      .then((messages) => {
        if (cancelled) return;
        if (messages === null) clearDraft();
        else setCommitMessages((savedThisVisit) => [...messages, ...savedThisVisit]);
      })
      .catch(() => {
        // The draft still works; its list of changes just isn't shown
      });

    return () => {
      cancelled = true;
    };
  }, [token, username, clearDraft]);

  const saveChanges = useCallback(
    async (changes: FileChange[], message: string) => {
      try {
        const saved = await commitToBranch(token, username, {
          existingForkOwner: draft?.forkOwner ?? null,
          existingBranchName: draft?.branchName ?? null,
          newBranchName: newDraftBranchName(),
          changes,
          message,
          onProgress: setProgress,
        });
        const next = { forkOwner: saved.forkOwner, branchName: saved.branchName };
        storeDraft(username, next);
        setDraft(next);
        setCommitMessages((messages) => [...messages, message]);
        setSubmitted(null);
      } finally {
        setProgress(null);
      }
    },
    [token, username, draft],
  );

  const submit = useCallback(
    async (title: string, body: string) => {
      if (!draft) throw new Error("There's no draft to submit");
      setProgress("Opening pull request...");
      try {
        const pr = await createPullRequest(
          token,
          title,
          body,
          `${draft.forkOwner}:${draft.branchName}`,
          config.repoBranch,
        );
        clearDraft();
        setSubmitted(pr);
        return pr;
      } finally {
        setProgress(null);
      }
    },
    [token, draft, clearDraft],
  );

  const value = useMemo<DraftContextValue>(
    () => ({
      draft,
      source: draft ? { owner: draft.forkOwner, ref: draft.branchName } : upstreamSource(),
      commitMessages,
      progress,
      hasUnsavedEdits,
      setHasUnsavedEdits,
      submitted,
      dismissSubmitted: () => setSubmitted(null),
      saveChanges,
      submit,
      discard: clearDraft,
    }),
    [draft, commitMessages, progress, hasUnsavedEdits, submitted, saveChanges, submit, clearDraft],
  );

  return <DraftContext.Provider value={value}>{children}</DraftContext.Provider>;
}

export function useDraft(): DraftContextValue {
  const value = useContext(DraftContext);
  if (!value) throw new Error("useDraft must be used inside a DraftProvider");
  return value;
}

