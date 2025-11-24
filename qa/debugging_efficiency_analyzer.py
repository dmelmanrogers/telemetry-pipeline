"""
Debugging Efficiency Analysis using Industry-Standard Metrics
Based on research from Microsoft PRIMO, Google Engineering Productivity, and GitHub Insights
"""

import numpy as np
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional, Tuple
from collections import defaultdict
import structlog
from dataclasses import dataclass

logger = structlog.get_logger()


@dataclass
class EfficiencyMetrics:
    """Industry-standard debugging efficiency metrics."""
    
    # Core metrics
    time_to_first_edit: float          # Normalized time until first code change
    edit_churn_rate: float             # Percentage of edits that were reworked
    exploration_ratio: float           # Breadth vs depth of exploration
    convergence_rate: float            # How directly developer moved to solution
    focus_score: float                 # Time spent in files that ended up in solution
    
    # Derived metrics
    efficiency_score: float            # Overall efficiency (0-1)
    debugging_velocity: float         # Files fixed per hour
    context_switching_rate: float     # How often switching between files
    
    # Percentile rankings (vs historical data)
    speed_percentile: int             # How fast compared to others
    efficiency_percentile: int        # How efficient compared to others
    
    # Interpretation
    debugging_style: str              # "focused", "exploratory", "systematic", "trial-error"
    performance_level: str            # "exceptional", "strong", "average", "needs-improvement"


class DebuggingEfficiencyAnalyzer:
    """
    Analyzes debugging patterns using metrics actually used in industry.
    Based on Microsoft Research and Google's developer productivity studies.
    """
    
    def __init__(self):
        # Historical percentiles (in production, load from database)
        self.benchmarks = {
            'duration_p25': 30,    # minutes
            'duration_p50': 60,
            'duration_p75': 120,
            'duration_p90': 180,
            'events_per_file_p25': 5,
            'events_per_file_p50': 10,
            'events_per_file_p75': 20,
            'churn_rate_p50': 0.2,
            'churn_rate_p75': 0.4
        }
    
    def analyze(
        self,
        events: List[Dict[str, Any]],
        final_solution: Dict[str, Any],
        metadata: Dict[str, Any]
    ) -> EfficiencyMetrics:
        """
        Analyze debugging efficiency using industry-standard metrics.
        """
        logger.info("Analyzing debugging efficiency with industry metrics")
        
        # Extract session duration
        duration_minutes = metadata.get('session', {}).get('duration_minutes', 60)
        
        # Calculate core metrics
        tfme = self._calculate_time_to_first_edit(events)
        churn_rate = self._calculate_edit_churn_rate(events)
        exploration_ratio = self._calculate_exploration_ratio(events)
        convergence_rate = self._calculate_convergence_rate(events, final_solution)
        focus_score = self._calculate_focus_score(events, final_solution)
        
        # Calculate velocity metrics
        files_changed = len(final_solution.get('files_changed', []))
        debugging_velocity = (files_changed / duration_minutes) * 60 if duration_minutes > 0 else 0
        
        # Calculate context switching
        context_switching_rate = self._calculate_context_switching(events)
        
        # Calculate percentile rankings
        speed_percentile = self._calculate_speed_percentile(duration_minutes, files_changed)
        efficiency_percentile = self._calculate_efficiency_percentile(
            events, files_changed, churn_rate
        )
        
        # Determine debugging style
        debugging_style = self._determine_debugging_style(
            exploration_ratio, convergence_rate, churn_rate, context_switching_rate
        )
        
        # Calculate overall efficiency score
        efficiency_score = self._calculate_overall_efficiency(
            tfme, churn_rate, convergence_rate, focus_score
        )
        
        # Determine performance level
        performance_level = self._determine_performance_level(
            efficiency_score, speed_percentile, efficiency_percentile
        )
        
        return EfficiencyMetrics(
            time_to_first_edit=tfme,
            edit_churn_rate=churn_rate,
            exploration_ratio=exploration_ratio,
            convergence_rate=convergence_rate,
            focus_score=focus_score,
            efficiency_score=efficiency_score,
            debugging_velocity=debugging_velocity,
            context_switching_rate=context_switching_rate,
            speed_percentile=speed_percentile,
            efficiency_percentile=efficiency_percentile,
            debugging_style=debugging_style,
            performance_level=performance_level
        )
    
    def _calculate_time_to_first_edit(self, events: List[Dict]) -> float:
        """
        Time to First Meaningful Edit (TFME) - Microsoft PRIMO metric.
        Measures how quickly developer starts making code changes.
        """
        if not events:
            return 1.0
        
        first_edit_idx = next(
            (i for i, e in enumerate(events) if e.get('type') == 'code_edit'),
            len(events)
        )
        
        # Normalize to 0-1 (0 is immediate, 1 is never)
        return first_edit_idx / len(events)
    
    def _calculate_edit_churn_rate(self, events: List[Dict]) -> float:
        """
        Edit Churn Rate - GitHub productivity metric.
        Measures how many edits were to files that were edited again.
        """
        code_edits = [e for e in events if e.get('type') == 'code_edit']
        
        if len(code_edits) <= 1:
            return 0.0
        
        file_edit_counts = defaultdict(int)
        for edit in code_edits:
            file_path = edit.get('data', {}).get('file_path', 'unknown')
            file_edit_counts[file_path] += 1
        
        # Files edited more than once indicate churn
        churned_edits = sum(count - 1 for count in file_edit_counts.values() if count > 1)
        total_edits = len(code_edits)
        
        return churned_edits / total_edits if total_edits > 0 else 0.0
    
    def _calculate_exploration_ratio(self, events: List[Dict]) -> float:
        """
        Exploration vs Exploitation - Google's metric.
        High ratio = exploring many files, Low = focused on few files.
        """
        file_events = [
            e for e in events 
            if e.get('type') in ['file_open', 'code_edit'] 
            and 'file_path' in e.get('data', {})
        ]
        
        if not file_events:
            return 0.5
        
        unique_files = len(set(e['data']['file_path'] for e in file_events))
        total_file_events = len(file_events)
        
        return unique_files / total_file_events if total_file_events > 0 else 0.5
    
    def _calculate_convergence_rate(
        self,
        events: List[Dict],
        final_solution: Dict
    ) -> float:
        """
        Solution Convergence Rate - Google Build Error Prediction metric.
        Measures if edits are progressively closer to final solution.
        """
        code_edits = [e for e in events if e.get('type') == 'code_edit']
        
        if not code_edits or not final_solution.get('files_changed'):
            return 0.5
        
        solution_files = {f['path'] for f in final_solution['files_changed']}
        
        # Track cumulative files edited
        cumulative_edited = set()
        convergence_scores = []
        
        for edit in code_edits:
            file_path = edit.get('data', {}).get('file_path', '')
            cumulative_edited.add(file_path)
            
            # Calculate Jaccard similarity to solution
            intersection = cumulative_edited & solution_files
            union = cumulative_edited | solution_files
            similarity = len(intersection) / len(union) if union else 0
            convergence_scores.append(similarity)
        
        if len(convergence_scores) <= 1:
            return convergence_scores[0] if convergence_scores else 0.5
        
        # Check if similarity is increasing (converging)
        improvements = sum(
            1 for i in range(1, len(convergence_scores))
            if convergence_scores[i] >= convergence_scores[i-1]
        )
        
        return improvements / (len(convergence_scores) - 1)
    
    def _calculate_focus_score(
        self,
        events: List[Dict],
        final_solution: Dict
    ) -> float:
        """
        Focus Score - Microsoft metric.
        Percentage of time spent in files that ended up in the solution.
        """
        if not final_solution.get('files_changed'):
            return 0.5
        
        solution_files = {f['path'] for f in final_solution['files_changed']}
        
        file_events = [
            e for e in events
            if e.get('type') in ['file_open', 'code_edit']
            and 'file_path' in e.get('data', {})
        ]
        
        if not file_events:
            return 0.0
        
        focused_events = [
            e for e in file_events
            if e['data']['file_path'] in solution_files
        ]
        
        return len(focused_events) / len(file_events)
    
    def _calculate_context_switching(self, events: List[Dict]) -> float:
        """
        Context Switching Rate - JetBrains/IntelliJ metric.
        How often developer switches between different files.
        """
        file_events = [
            e.get('data', {}).get('file_path', '')
            for e in events
            if e.get('type') in ['file_open', 'code_edit']
            and 'file_path' in e.get('data', {})
        ]
        
        if len(file_events) <= 1:
            return 0.0
        
        switches = sum(
            1 for i in range(1, len(file_events))
            if file_events[i] != file_events[i-1]
        )
        
        return switches / (len(file_events) - 1)
    
    def _calculate_speed_percentile(
        self,
        duration_minutes: int,
        files_changed: int
    ) -> int:
        """
        Calculate speed percentile compared to historical data.
        """
        # Adjust duration by complexity (files changed)
        adjusted_duration = duration_minutes / max(files_changed, 1)
        
        if adjusted_duration < self.benchmarks['duration_p25']:
            return 90  # Top 10%
        elif adjusted_duration < self.benchmarks['duration_p50']:
            return 75  # Top 25%
        elif adjusted_duration < self.benchmarks['duration_p75']:
            return 50  # Top 50%
        elif adjusted_duration < self.benchmarks['duration_p90']:
            return 25  # Top 75%
        else:
            return 10  # Bottom 10%
    
    def _calculate_efficiency_percentile(
        self,
        events: List[Dict],
        files_changed: int,
        churn_rate: float
    ) -> int:
        """
        Calculate efficiency percentile compared to historical data.
        """
        events_per_file = len(events) / max(files_changed, 1)
        
        # Efficiency based on events per file and churn
        if events_per_file < self.benchmarks['events_per_file_p25'] and \
           churn_rate < self.benchmarks['churn_rate_p50']:
            return 90  # Very efficient
        elif events_per_file < self.benchmarks['events_per_file_p50']:
            return 75
        elif events_per_file < self.benchmarks['events_per_file_p75']:
            return 50
        else:
            return 25
    
    def _determine_debugging_style(
        self,
        exploration_ratio: float,
        convergence_rate: float,
        churn_rate: float,
        context_switching_rate: float
    ) -> str:
        """
        Classify debugging style based on patterns.
        """
        if convergence_rate > 0.7 and churn_rate < 0.2:
            return "focused"
        elif exploration_ratio > 0.5 and context_switching_rate > 0.6:
            return "exploratory"
        elif convergence_rate > 0.5 and context_switching_rate < 0.4:
            return "systematic"
        else:
            return "trial-and-error"
    
    def _calculate_overall_efficiency(
        self,
        tfme: float,
        churn_rate: float,
        convergence_rate: float,
        focus_score: float
    ) -> float:
        """
        Calculate weighted overall efficiency score.
        """
        # Lower TFME is better (invert it)
        tfme_score = 1.0 - tfme
        
        # Lower churn is better (invert it)
        churn_score = 1.0 - churn_rate
        
        # Weighted combination
        efficiency = (
            0.2 * tfme_score +      # Quick to start
            0.3 * churn_score +     # Minimal rework
            0.3 * convergence_rate + # Direct path
            0.2 * focus_score       # Focused on solution
        )
        
        return min(1.0, max(0.0, efficiency))
    
    def _determine_performance_level(
        self,
        efficiency_score: float,
        speed_percentile: int,
        efficiency_percentile: int
    ) -> str:
        """
        Determine overall performance level.
        """
        avg_percentile = (speed_percentile + efficiency_percentile) / 2
        
        if efficiency_score > 0.8 and avg_percentile > 75:
            return "exceptional"
        elif efficiency_score > 0.6 and avg_percentile > 50:
            return "strong"
        elif efficiency_score > 0.4:
            return "average"
        else:
            return "needs-improvement"


def generate_efficiency_report(metrics: EfficiencyMetrics) -> str:
    """
    Generate human-readable efficiency report.
    """
    # Performance emoji
    perf_emoji = {
        "exceptional": "🏆",
        "strong": "⭐",
        "average": "📊",
        "needs-improvement": "📈"
    }
    
    # Style descriptions
    style_desc = {
        "focused": "Direct problem-solving with minimal exploration",
        "exploratory": "Broad investigation before narrowing to solution",
        "systematic": "Methodical step-by-step approach",
        "trial-and-error": "Iterative testing and refinement"
    }
    
    report = f"""
DEBUGGING EFFICIENCY ANALYSIS
════════════════════════════════════════════════

{perf_emoji.get(metrics.performance_level, '📊')} Performance Level: {metrics.performance_level.upper()}

📈 EFFICIENCY METRICS
─────────────────────
Overall Efficiency Score: {metrics.efficiency_score:.1%}
Speed Percentile: Top {100-metrics.speed_percentile}%
Efficiency Percentile: Top {100-metrics.efficiency_percentile}%

⚡ VELOCITY METRICS
─────────────────────
• Time to First Edit: {(1-metrics.time_to_first_edit)*100:.0f}% speed
• Debugging Velocity: {metrics.debugging_velocity:.2f} files/hour
• Edit Churn Rate: {metrics.edit_churn_rate:.1%} rework

🎯 APPROACH ANALYSIS
─────────────────────
• Debugging Style: {metrics.debugging_style.upper()}
  {style_desc.get(metrics.debugging_style, '')}

• Exploration Ratio: {metrics.exploration_ratio:.1%}
  {'(Wide exploration)' if metrics.exploration_ratio > 0.5 else '(Focused approach)'}

• Solution Convergence: {metrics.convergence_rate:.1%}
  {'(Direct path to solution)' if metrics.convergence_rate > 0.7 else '(Indirect path)'}

• Focus Score: {metrics.focus_score:.1%}
  (Time spent in solution files)

• Context Switching: {metrics.context_switching_rate:.1%}
  {'(High)' if metrics.context_switching_rate > 0.6 else '(Low)'}

💡 INSIGHTS
─────────────────────"""
    
    insights = []
    
    if metrics.time_to_first_edit < 0.2:
        insights.append("Quick to start making changes - no analysis paralysis")
    elif metrics.time_to_first_edit > 0.5:
        insights.append("Slow to make first edit - consider earlier hypothesis testing")
    
    if metrics.edit_churn_rate < 0.2:
        insights.append("Low rework rate - changes were well-considered")
    elif metrics.edit_churn_rate > 0.4:
        insights.append("High churn - consider more planning before editing")
    
    if metrics.convergence_rate > 0.7:
        insights.append("Excellent convergence - efficient path to solution")
    elif metrics.convergence_rate < 0.3:
        insights.append("Poor convergence - debugging path was indirect")
    
    if metrics.focus_score > 0.7:
        insights.append("High focus - time well spent on solution files")
    elif metrics.focus_score < 0.3:
        insights.append("Low focus - excessive exploration of irrelevant files")
    
    report += "\n" + "\n".join(insights) if insights else "\nNo specific recommendations"
    
    return report
