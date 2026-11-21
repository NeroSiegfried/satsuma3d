/* SPDX-FileCopyrightText: 2013 Blender Authors
 *
 * SPDX-License-Identifier: GPL-2.0-or-later */

/** \file
 * \ingroup depsgraph
 *
 * Evaluation engine entry-points for Depsgraph Engine.
 */

#include "BKE_lock_exp.hh"
#include "BKE_scene.hh"

#include "DNA_scene_types.h"

#include "DEG_depsgraph.hh"
#include "DEG_depsgraph_query.hh"
#include "DEG_depsgraph_writeback_sync.hh"

#include "intern/eval/deg_eval.h"
#include "intern/eval/deg_eval_flush.h"

#include "intern/node/deg_node.hh"
#include "intern/node/deg_node_operation.hh"

#include "intern/depsgraph.hh"
#include "intern/depsgraph_tag.hh"

namespace blender {

static void deg_flush_updates_and_refresh(deg::Depsgraph *deg_graph,
                                          const DepsgraphEvaluateSyncWriteback sync_writeback)
{
  BLI_assert(!deg_graph->need_update_relations);

  /* Update the time on the cow scene. */
  if (deg_graph->scene_cow) {
    BKE_scene_frame_set(deg_graph->scene_cow, deg_graph->frame);
  }

  /* Lock experiment: this evaluation runs, so a skipped one is caught up. */
  deg_graph->lock_exp_skipped = false;

  deg::graph_tag_ids_for_visible_update(deg_graph);
  deg::deg_graph_flush_updates(deg_graph);
  BLI_assert(deg_graph->sync_writeback_callbacks.is_empty());
  deg_graph->sync_writeback = sync_writeback;
  deg::deg_evaluate_on_refresh(deg_graph);

  if ((deg_graph->sync_writeback == DEG_EVALUATE_SYNC_WRITEBACK_YES) && deg_graph->is_active) {
    for (std::function<void()> &fn : deg_graph->sync_writeback_callbacks) {
      fn();
    }
  }
  deg_graph->sync_writeback = DEG_EVALUATE_SYNC_WRITEBACK_NO;
  deg_graph->sync_writeback_callbacks.clear();
}

/**
 * Lock experiment (`trace`): log an evaluation that starts while a job holds the interface
 * lock. The evaluation still runs.
 */
static void deg_lock_exp_trace(Depsgraph *graph, const char *function, const bool tagged)
{
  const bke::lock_exp::EventClass event_class = bke::lock_exp::trace_classify();
  if (event_class == bke::lock_exp::EventClass::None) {
    return;
  }
  const Scene *scene = DEG_get_input_scene(graph);
  const ViewLayer *view_layer = DEG_get_input_view_layer(graph);
  const bool own_depsgraph = BKE_scene_get_depsgraph(scene, view_layer) == graph;
  bke::lock_exp::trace_log(event_class, function, own_depsgraph, tagged);
}

static bool deg_lock_exp_is_own(Depsgraph *graph)
{
  const Scene *scene = DEG_get_input_scene(graph);
  const ViewLayer *view_layer = DEG_get_input_view_layer(graph);
  return BKE_scene_get_depsgraph(scene, view_layer) == graph;
}

bool DEG_lock_exp_skip(Depsgraph *graph, const char *function)
{
  using namespace bke::lock_exp;
  if (!(on(SKIP) || on(SKIPALL)) || !main_thread_job_holds_lock()) {
    return false;
  }
  const bool own_depsgraph = deg_lock_exp_is_own(graph);
  if (!own_depsgraph && !on(SKIPALL)) {
    return false;
  }
  deg::Depsgraph *deg_graph = reinterpret_cast<deg::Depsgraph *>(graph);
  if (on(TRACE)) {
    trace_log(EventClass::Skip, function, own_depsgraph, !DEG_is_fully_evaluated(graph));
  }
  /* The tags stay in the graph. The frame is not stored, so the next refresh sees the scene's
   * frame differ from the graph's and tags the time source. */
  deg_graph->lock_exp_skipped = true;
  return true;
}

void DEG_evaluate_on_refresh(Depsgraph *graph, const DepsgraphEvaluateSyncWriteback sync_writeback)
{
  if (bke::lock_exp::switches != 0) [[unlikely]] {
    if (DEG_lock_exp_skip(graph, "DEG_evaluate_on_refresh")) {
      return;
    }
    if (bke::lock_exp::on(bke::lock_exp::TRACE)) {
      deg_lock_exp_trace(graph, "DEG_evaluate_on_refresh", !DEG_is_fully_evaluated(graph));
    }
  }
  deg::Depsgraph *deg_graph = reinterpret_cast<deg::Depsgraph *>(graph);
  const Scene *scene = DEG_get_input_scene(graph);
  const float frame = BKE_scene_frame_get(scene);
  const float ctime = BKE_scene_ctime_get(scene);

  if (deg_graph->frame != frame || ctime != deg_graph->ctime) {
    deg_graph->tag_time_source();
    deg_graph->frame = frame;
    deg_graph->ctime = ctime;
  }
  else if (scene->id.recalc & ID_RECALC_FRAME_CHANGE) {
    /* Comparing depsgraph & scene frame fails in the case of undo,
     * since the undo state is stored before updates from the frame change have been applied.
     * In this case reading back the undo state will behave as if no updates on frame change
     * is needed as the #Depsgraph.ctime & frame will match the values in the input scene.
     * Use #ID_RECALC_FRAME_CHANGE to detect that recalculation is necessary. see: #66913. */
    deg_graph->tag_time_source();
  }

  deg_flush_updates_and_refresh(deg_graph, sync_writeback);
}

void DEG_evaluate_on_framechange(Depsgraph *graph,
                                 float frame,
                                 const DepsgraphEvaluateSyncWriteback sync_writeback)
{
  if (bke::lock_exp::switches != 0) [[unlikely]] {
    if (DEG_lock_exp_skip(graph, "DEG_evaluate_on_framechange")) {
      return;
    }
    if (bke::lock_exp::on(bke::lock_exp::TRACE)) {
      deg_lock_exp_trace(graph, "DEG_evaluate_on_framechange", true);
    }
  }
  deg::Depsgraph *deg_graph = reinterpret_cast<deg::Depsgraph *>(graph);
  const Scene *scene = DEG_get_input_scene(graph);

  deg_graph->tag_time_source();
  deg_graph->frame = frame;
  deg_graph->ctime = BKE_scene_frame_to_ctime(scene, frame);
  deg_flush_updates_and_refresh(deg_graph, sync_writeback);
}

}  // namespace blender
