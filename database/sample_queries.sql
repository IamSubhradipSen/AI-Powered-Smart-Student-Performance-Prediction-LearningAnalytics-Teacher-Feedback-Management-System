-- Student's SGPA/CGPA history
SELECT * FROM semester_results WHERE student_id='STU0001' ORDER BY semester_id;
-- All feedback visible to the student
SELECT tf.*,t.full_name,s.subject_name,GROUP_CONCAT(fk.keyword,', ') observations
FROM teacher_feedback tf JOIN teachers t USING(teacher_id) JOIN subjects s USING(subject_id)
LEFT JOIN feedback_items fi USING(feedback_id) LEFT JOIN feedback_keywords fk USING(keyword_id)
WHERE tf.student_id='STU0003' AND tf.status='visible' GROUP BY tf.feedback_id ORDER BY tf.created_at DESC;
