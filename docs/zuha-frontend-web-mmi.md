# Frontend web MMI

**Owner:** Zuha Umar  
**System:** Overhead Line Alarm Classification System (OACS), contract Q115388, Tuen Ma Line and Tung Chung Line

Build four modules:

1. Verification
2. Dashboard
3. Admin
4. Machine learning

The web UI must let a user see how the machine learning model is performing.

## 1. Verification module

The verification module lets a user do all of the following:

- Query alarm information.
- View and edit an alarm, including adding tags.
- Label alarm records manually.

**Appendix C screens**

- Figure 2a. Verification module — View / edit the alarm records
- Figure 2b. Verification module — Edit / label the alarm record detail

## 2. Dashboard module

The dashboard module lets a user do all of the following:

- View and interact with reports, charts, the dashboard, and the statistical analysis produced by OACS. Use the predefined combination of fields in the OACS datasets. Provide filtering and sorting.
- Review label effort on a separate page. Track maintenance ground-truth activity by user. Filter that page by day or month, fault section, main line, and track direction (up, down, or all).
- Review predicted results against ground truth in a monthly view and a weekly view.
- Use the model accuracy chart to compare ground truth for a correct spark and a wrong spark, so a user can judge whether the model should be retrained.
- Show the number of faults on a chart, so the need to retrain is visible.
- Show whether model performance is likely to improve or decline. Do this by charting the percentage change of the verified ground truth.
- Monitor operator performance with an activity chart. The chart shows how often each operator does labelling work.
- Export reports and graphs.
- Compare results before and after site adjustments. The comparison uses flexible dashboard filters.

**Appendix C screen**

- Figure 3. Dashboard module

## 3. Admin module

### User management

- Create a user.
- Modify a user.
- Delete a user.
- User login.
- User logout.

### Role management

- Create a role.
- Modify a role.
- Delete a role.
- Serve multiple roles. Each role has its own access rights and functions.

### Data management

- Import and export alarm information, including manually labelled records and inference-labelled records, and associated information such as images.
- Let users export and download the data they need in common file formats.

### Admin requirements

- After the session is authenticated, the user can use the OACS MMI within 5 seconds.
- Log the user out automatically after a fixed period. Propose that period. The Engineer approves it.
- The current account’s role grants the user’s privileges. User types are predefined.
- Users with different roles see different screens, different information, and different functions.
- The web application works in Google Chrome, Firefox, and Microsoft Edge.
- Performance does not degrade when several users are on the system at the same time.

**Appendix C screens**

- Figure 1a. Admin module: User management — View the current user
- Figure 1b. Admin module: User management — Create a new user
- Figure 1c. Admin module: Role management — View / edit a user role
- Figure 1d. Admin module: Data management — View / export the alarm record
- Figure 1e. Admin module: Data management — View / export the alarm media file

## 4. Machine learning module

### Model training — New training

- Train a new model from the input data configuration.

### Model training — Training result

- Train a new model.
- Review trained-model performance on the OACS datasets. Provide filtering and sorting. Show at least these fields:
  - Training id / name
  - Trained model storage
  - Training job creation time
  - Training job duration
  - Training job status
  - Deployment status
- Deploy the selected model.
- Build the reports, charts, and dashboard for the training result, and present the statistical analysis for the predefined combination of fields. Provide filtering and sorting. Include:
  - F1 curve
  - Confusion matrix

### Inference admin — New inference job

- Label the selected alarm records in one click, using machine learning inference.
- Label the selected alarm records with machine learning inference.

### Inference admin — Inference result

- Query and view historical inference records on the OACS datasets. Provide filtering and sorting. Show at least these fields:
  - Inference job id / name
  - Inference job creation time
  - Inference job duration
  - Inference job status
  - Inference job alarm records
  - Inference job output

**Appendix C screens**

- Figure 4a. Machine learning module: Model training — New training
- Figure 4b. Machine learning module: Model training — Training result (training model result)
- Figure 4b. Machine learning module: Model training — Training result (F1 curve)
- Figure 4c. Machine learning module: Model training — Training result (Confusion matrix)
- Figure 5a. Inference admin — New inference job (one-click inference loading)
- Figure 5b. Inference admin — New inference job (one-click inference completion)
- Figure 5c. Inference admin — New inference job (review the alarm record with the inference detail)
- Figure 5d. Inference admin — Inference result

## Where to read the suggested layout

Open Appendix C in the Particular Specification PDF:

`docs/tender/particular_specification_for_q115388.pdf`

Match each screen you build to the figure names above. The appendix is the suggested MMI, and section 4.2 is the behaviour those screens must support.
