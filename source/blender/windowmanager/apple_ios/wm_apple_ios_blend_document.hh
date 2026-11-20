/* SPDX-FileCopyrightText: 2026 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once

#import <UIKit/UIKit.h>

/**
 * A Blender file as an iOS document. Blender reads and writes the file itself; the document
 * coordinates access to it and saves changes without being asked, as documents do on iPadOS.
 */
@interface WMIOSBlendDocument : UIDocument
@property(nonatomic) BOOL templateDocument;
/** Follows Blender's unsaved changes, which drive saving. */
- (void)setBlenderModified:(BOOL)modified;
/**
 * Save now, if there are changes. Documents save only when closed and when the app leaves the
 * foreground, never while being edited: writing the file and its preview would interrupt work.
 */
- (void)saveChangesWithCompletionHandler:(void (^)(BOOL success))completionHandler;
/** Save now, as a save along the way writes, when anything changed since the last save. */
- (void)saveNow;
/** Blender loads the document's file again, as when it opened; `revert` only names it so in the
 * log (Revert has removed the auto-save first, see #WM_apple_ios_document_command). */
- (void)reopen:(BOOL)revert;
/** A write was refused, see #WM_apple_ios_document_write: Blender has another file loaded. */
@property(nonatomic, readonly) BOOL refused;
/** What the header says about the document while it is not saved (ROUND6 SAFE-1), or nil. */
@property(nonatomic, readonly) NSString *status;
/**
 * A save the person asked for (‹, opening another document): its failure is said every time,
 * with Close Without Saving when `closing`. `completion` runs once the outcome was said.
 */
- (void)saveForPerson:(BOOL)closing completion:(void (^)(BOOL success))completion;
/** The next save is the person's, as #saveForPerson:completion:, for a save UIKit makes itself,
 * such as closing. */
- (void)prepareToSaveForPerson:(BOOL)closing;
/** The header's status was tapped: say why again, with what can be done. */
- (void)statusTapped;
/** Not written until the person answers (ROUND6 SAFE-2), see #presentHold:. */
@property(nonatomic, readonly) BOOL held;
/** Kept read-only, as the person answered: never written. */
@property(nonatomic, readonly) BOOL readOnly;
/** Held or read-only with work not in the file: closing must ask first. */
@property(nonatomic, readonly) BOOL needsAnswerBeforeClosing;
/** Ask the held document's question; `closing` for ‹ or opening another document. */
- (void)presentHold:(BOOL)closing;
/** The question's answers, as its buttons give them: 1 Save Here Anyway, 2 Keep Read-Only (Close
 * Without Saving when `closing`); and Save a Copy and Work on That. */
- (void)answerHold:(int)answer closing:(BOOL)closing;
- (void)saveCopyAndWorkOnIt;
/** Revert, as File › Revert asks for it: Blender's question first, then the work set aside as
 * Recovered Work and the file read again (ROUND6 SAFE-5). */
- (void)revertAsked;
/** Close Without Saving, as its button: Blender's auto-save keeps the work. */
- (void)closeWithoutSaving;
/** The recovered-work question's answers, as its buttons give them: Continue from It, or Open as
 * Last Saved (ROUND6 SAFE-5). */
- (void)answerRecovered:(BOOL)keep;
/** The work set aside as Recovered Work, then the file read again; stops when it cannot be kept. */
- (void)openAsLastSaved:(const char *)why;
@end

/**
 * The document's file as it is now, for Save As and Share (ROUND6 SAFE-1): the document saved in
 * place; or, when that cannot be written (refused, failed), a fresh copy of what Blender has
 * loaded, written from memory. `done` gets nil when neither could be written, said in an alert.
 */
void wm_apple_ios_document_file_now(UIViewController *presenter, void (^done)(NSURL *url));

/**
 * Save As (ROUND5 9D.2, decision 63): the document saved, then a copy exported where the person
 * picks, the window staying on its document. Save a Copy when a write was refused: what is loaded,
 * written as a copy and exported. From the shell's menu, Blender's Save As in either interface and
 * the refusal's alert. \a presenter may be nil: the topmost view then presents.
 */
void wm_apple_ios_document_save_as(UIViewController *presenter);
/**
 * The work set aside as Recovered Work (#WM_apple_ios_document_set_aside), waiting for the
 * engine: off the main queue only. False when it could not be kept, which the engine has said:
 * the caller must not go on (ROUND7 U4d).
 */
bool wm_apple_ios_document_set_aside_wait(const char *why);
/** The view controller a sheet or alert is presented from: the topmost of the shown window. */
UIViewController *wm_apple_ios_top_presenter();

/**
 * Copy a validated document seed ("" aliases General) to a temporary location,
 * for the document browser to add as a new document. Calls `completion` on the main thread, with
 * nil on failure.
 */
void wm_apple_ios_document_create(NSString *app_template, void (^completion)(NSURL *url));

/** Bundled, versioned templates with resolved seed and preview URLs. No Blender calls. */
NSArray<NSDictionary *> *wm_apple_ios_document_templates();
void wm_apple_ios_template_save(NSString *title,
                                NSDictionary *presentation,
                                void (^completion)(NSString *error));
/** Personal templates only, except Duplicate which also accepts bundled templates. */
BOOL wm_apple_ios_template_manage(NSString *identifier, NSString *action, NSString *title);
