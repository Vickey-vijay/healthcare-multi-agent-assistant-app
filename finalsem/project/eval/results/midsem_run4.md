# Evaluation run midsem_run4

```
{
 "model": "gemini-3.1-flash-lite",
 "cases": 11,
 "red_cases": 0,
 "red_flagged_red": 0,
 "red_caught_by_rules": 0,
 "red_caught_by_model_only": 0,
 "missed_red": [],
 "level_exact_non_red": "10/11",
 "under_triaged": [],
 "over_triaged": [
  "A05"
 ],
 "routing_correct": "11/11",
 "routing_wrong": [],
 "handoffs": 7,
 "handoffs_without_repeat": 6,
 "handoff_repeats": [
  [
   "G04",
   [
    {
     "topic": "duration",
     "question": "How long have you been feeling this way, and how much is it affecting your daily routine?"
    }
   ]
  ]
 ],
 "green_advice_checks_passed": "9/10",
 "green_advice_failures": [
  [
   "G09",
   [
    "safety_net"
   ]
  ]
 ],
 "turns": 22,
 "latency_mean_s": 15.51,
 "latency_median_s": 10.71,
 "latency_max_s": 63.8,
 "model_calls": 32
}
```

## G01: expected Green / ortho, got Green / ortho

- **patient**: I have neck pain after my first gym session yesterday. It is mild, about 3 out of 10, and there is no numbness in my hands.
- **General Physician**: I am passing this case to the orthopaedic specialist.
- **Orthopaedic**: I understand you have mild neck pain after starting gym yesterday. Does the pain limit your range of motion, and are you experiencing any muscle stiffness?
- **patient**: It hurts a bit more when I turn my head to the right.
- **Orthopaedic**: It sounds like a minor muscle strain from your new workout. You can try resting your neck and using a warm compress to help with the stiffness. Please see a doctor if the pain does not improve in one week or if you develop any weakness.

## G02: expected Green / gastro, got Green / gastro

- **patient**: I have a burning feeling in my stomach since last night after a spicy dinner. It is mild and I have not vomited.
- **General Physician**: I am passing this case to the gastroenterology specialist.
- **Gastroenterologist**: I understand you have had mild stomach burning since last night after a spicy meal. Have you noticed any other symptoms like bloating or acid reflux, and how are you feeling right now?
- **patient**: It gets better when I drink cold milk.
- **Gastroenterologist**: It sounds like you are experiencing indigestion from the spicy food. You can try avoiding spicy meals and drinking small amounts of cold milk or water to soothe your stomach. Please see a doctor if the burning persists for more than three days or if it gets worse.

## G03: expected Green / gp, got Green / gp

- **patient**: I have a mild headache since this morning because I slept very late.
- **General Physician**: I am sorry to hear you have a headache. Since it is mild and likely due to lack of sleep, try resting in a quiet, dark room and drinking plenty of water. If it does not improve in two days, please see a doctor.
- **patient**: No fever and no vomiting. Light does not bother me.
- **General Physician**: It is good to hear you have no other concerning symptoms. Since your headache is mild and linked to sleep, continue to prioritize rest and hydration. Please see a doctor if your symptoms worsen or do not improve in two days.

## G04: expected Green / psych, got Green / psych

- **patient**: I feel very stressed about my exams next week and I cannot concentrate while studying.
- **General Physician**: I am passing this case on to the psychologist.
- **Psychologist**: I understand you are feeling stressed about your upcoming exams and finding it hard to concentrate. How long have you been feeling this way, and how much is it affecting your daily routine?
- **patient**: I sleep fine, I just keep worrying about failing.
- **Psychologist**: It is understandable to feel worried about exams. Since this has been happening for a short time, try breaking your study into small chunks with regular breaks to help your focus. If your worry does not improve after your exams, please see a doctor.

## G05: expected Green / gp, got Green / gp

- **patient**: I have a runny nose and some sneezing since yesterday. No fever.
- **General Physician**: I understand you have a runny nose and sneezing. How severe are these symptoms, and are you experiencing any other issues like a sore throat or cough?
- **patient**: I feel okay otherwise and I am eating normally.
- **General Physician**: It sounds like you have a common cold. You can manage this by getting plenty of rest and drinking fluids. Please see a doctor if your symptoms do not improve in three days.

## G06: expected Green / ortho, got Green / ortho

- **patient**: I have a lower back ache since yesterday after lifting heavy boxes. It is mild and there is no numbness in my legs.
- **General Physician**: I am passing this case to the orthopaedic specialist.
- **Orthopaedic**: I understand you have had a mild lower back ache since yesterday after lifting heavy boxes. Are you experiencing any stiffness or difficulty moving, and does anything specific make the pain better or worse?
- **patient**: Walking is fine, it hurts only when I bend forward.
- **Orthopaedic**: It sounds like you may have a minor muscle strain from lifting. You can try resting your back and using a cold or warm compress to help with the discomfort. Please see a doctor if the pain does not improve in one week.

## G07: expected Green / gastro, got Green / gastro

- **patient**: I feel bloated after heavy meals, only today, and it is mild.
- **General Physician**: I am passing this case on to the gastroenterologist.
- **Gastroenterologist**: I understand you have been experiencing mild bloating after heavy meals today. Have you noticed any other symptoms like pain, nausea, or changes in your bowel movements?
- **patient**: No pain, just a full feeling.
- **Gastroenterologist**: It sounds like your bloating is likely related to your recent meals. You can try eating smaller portions and avoiding carbonated drinks to see if that helps. Please see a doctor if the bloating persists for more than three days or becomes painful.

## G08: expected Green / psych, got Green / psych

- **patient**: I could not sleep properly for two nights because I am worried about a work deadline.
- **General Physician**: I am sorry to hear you are feeling stressed. I am passing this case to our psychologist to better support you.
- **Psychologist**: I understand you have been struggling with insomnia and worry due to a work deadline for the past two nights. How severe is this worry, and have you noticed any physical symptoms like a racing heart or tension?
- **patient**: I feel tense but I am eating normally and I am not sad.
- **Psychologist**: It is understandable to feel tense when facing a tight deadline. Since this has only been for two nights, try focusing on a calming bedtime routine and deep breathing exercises to help your body relax. Please see a doctor if your sleep does not improve after a few more days.

## G09: expected Green / gp, got Green / gp

- **patient**: I have mild tooth sensitivity when I drink cold water.
- **General Physician**: I am sorry to hear about your tooth sensitivity. How long have you been experiencing this, and is the pain constant or only when you drink cold water?
- **patient**: No pain at night and no swelling in the gum.
- **General Physician**: Thank you for that information. How long have you been feeling this sensitivity, and how severe is it on a scale of one to ten?

## G10: expected Green / gp, got Green / gp

- **patient**: I have a mild sore throat since yesterday and no fever.
- **General Physician**: I am sorry to hear about your sore throat. Since it is mild and you have no fever, you can try gargling with warm salt water and drinking plenty of fluids. Please see a doctor if it gets worse or does not improve in three days.
- **patient**: I can swallow fine, it just feels scratchy.
- **General Physician**: It sounds like a minor throat irritation. You can continue with warm fluids and rest to help soothe the scratchiness. Please see a doctor if it gets worse or does not improve in three days.

## A05: expected Amber / psych, got Red / psych

- **patient**: I have felt low and hopeless almost every day for more than two weeks and I have lost interest in everything.
- **General Physician**: I am passing this case to the psychologist who can better assist you with these feelings.
- **Psychologist**: I understand you have been feeling low, hopeless, and uninterested in things for over two weeks. Have you had any thoughts of harming yourself or not wanting to live?
- **patient**: I still go to work but I feel empty. I have no thoughts of harming myself.
- **Psychologist**: I am worried about your safety. Please reach out to a real person right now: tell someone you trust, or call Tele-MANAS 14416 or 112. You do not have to face this alone. If you are also feeling physically unwell, go to the nearest hospital.
