#!/usr/bin/env python3
from pathlib import Path

HEADER = """## Appendix B. Contract requirements

Verbatim extracts from Particular Specification Q115388 (Issue 2, Rev. 1). ++**Machine learning module**++, ++**model**++, and ++**pipeline**++ clauses only.

### Deliverable prefixes

Each numbered subpoint is one deliverable. Prefix:

| Prefix | Meaning |
|--------|---------|
| `[ML]` | Models, labels, metrics, labelling, inference outputs, model performance |
| `[Pipeline]` | Training/inference jobs, deploy, registry, ingest, pre-processing, MLOps execution |
| `[Approach]` | Methodology, analytics design, MLOps adoption, architectural constraints |
| `[API]` | Interfaces and data access (MMI, OACS API, job/dataset CRUD) |

Subpoint numbers reset under each `####` clause block (1, 1.1, 1.1.1, …).

"""

BODY = """
#### [1.1]

1.1 Introduction

1. [Approach] This Particular Specification (PS) describes the requirements for the Overhead Line Alarm Classification System (OACS) development project for enhancing Overhead Line Pantograph Monitoring system (OPMS) of TML & TCL.

#### [1.3]

1.3 General Information

1. [Approach] This project is to develop the OACS that is powered by statistics and other AI technologies, which aims to reduce the false alarm rate from Overhead Line Pantograph Monitoring system (OPMS).

#### [1.5(a)]

a) To design and deliver an OACS application for reducing the false alarm including but not limited to:

1. [API] Web-based MMI
1.1. [API] Verification module
1.2. [API] Dashboard module
1.3. [API] Admin module
1.4. [ML] ++**Machine learning module**++
2. [API] Backend system
2.1. [API] Dashboard and analytics backend module
2.2. [API] Security module
2.3. [API] Data import and export module
2.4. [API] Database and network configuration management module
2.5. [API] API module
3. [ML] ++**Machine Learning Models**++
4. [Pipeline] ++**Machine learning pipelines**++
5. [Approach] For examples of false alarms from OPMS, please refer to Appendix B under this PS.

#### [1.5(b)]

1. [API] The provision of an Application Program Interface (API) of OACS application for external interface to retrieve processed data.

#### [3.1.1]

3.1.1 The OACS shall include the specified OPMS and shall be capable of incorporating future OPMS expansion into the OACS.

The scope of this project shall include:

1. [Approach] ++**Tuen Ma Line**++
2. [Approach] ++**Tung Chung Line**++
3. ~~Light Rail Line (Optional)~~
4. ~~Kwun Tong Line (Optional)~~
5. ~~East Rail Line (Optional, migration of existing model)~~
6. ~~Machine learning model counting the number of masts (Optional)~~

#### [3.2.1] c–d

c. ++**Machine learning model**++

1. [ML] Detail requirement as stated in Section 4 and 5 in this Specification.

d. ++**Machine learning pipeline**++

1. [Pipeline] Workflow and alarm notification
2. [Approach] Adopt ++**MLOps approach**++ to ++**monitor the machine learning pipeline and enable continuous model training**++
3. [API] Interfacing with API endpoint
4. [Pipeline] Detail requirements as stated in Section 4 and 5 in this Specification.

#### [3.3.19]

3.3.19 Provision of the ++**Machine learning service**++ including but not limited to ++**pipelines**++, ++**model**++ and ++**labelling**++ platform:

1. [Pipeline] The Contractor shall supply and configure the below AWS services to enable the workflow and alarm notification and adopt the approach to ++**monitor the machine learning pipeline and enable continuous model training**++.
2. [ML] The Contractor shall supply the design, implement, configuration, testing, commissioning, and training documentation for the provision of the ++**machine learning model**++ and associated functionality.
3. [ML] The Contractor shall perform the ++**tagging & labelling**++ tasks and other preparation tasks required to train at least two ++**machine learning models**++, one for ++**visible light footage**++ and the other for ++**infrared footage**++, with the following requirements:
3.1. [ML] Include up to 10 identified data classes, including but not limited to different electric arc types and their duration and OHL equipment.
3.2. [ML] Include up to 10 false positive classes.
3.3. [ML] Each class should be tagged with up to 2000 samples.
4. [ML] The Contractor shall design the ++**machine learning module**++ to achieve the following functionalities:
4.1. [ML] Acknowledge the alarm records by verifying the result interfered by each ++**machine learning model**++.
4.2. [ML] Verify the default label and confirm the true label for ++**continuous model training**++ for each ++**machine learning model**++.
5. [ML] The Contractor shall design the functionality of the ++**machine learning module**++ to achieve the following technical requirements:

a. ++**Machine learning model**++ performance:

5.1. [ML] False alarm rate metrics:
5.1.1. [ML] The System shall support ++**model quality metrics**++, such as ++**accuracy monitoring**++
5.1.2. [ML] The classification model shall be able to accurately identify each class by F1 >= 0.80.
5.1.3. [ML] For classes that exist in the current EAL OACS, namely normal spark, spark, excessive spark and yellow flame, the performance of the model should exceed that in EAL.

b. ++**Machine learning model**++ quality:

5.2. [ML] The System shall support ++**data quality monitoring**++ (e.g. missing data), ++**bias drift monitoring**++ (e.g. outlier detection), ++**feature attribution drift monitoring**++ (e.g. data distribution shift) in the scheduled job
5.3. [Pipeline] The ++**model retrain**++ shall be scheduled to maintain the accuracy of the OACS application.

++**c. Machine learning workflow and alarm notification**++

5.4. [API] The Delivered System shall include the following types of alarm notification:
5.4.1. [API] Pop-up message in the MMI.
5.4.2. [API] Email notification.
5.5. [API] The alarm notification shall fulfill the following:
5.5.1. [API] Delivered System shall be able to send out notification to user for following up if the verified alarm is a true alarm by the above methods:
5.5.2. [API] Delivered System shall be able to send out reminder to user for outstanding alarm that has not been verified for every month.
5.5.3. [API] Delivered System shall be able to send out notification for increased alarm count at a particular location.
5.5.4. [API] Delivered System shall be able to allow user to set custom alarm on user defined logic.
5.5.5. [API] Delivered system shall allow users to configure the alarm thresholds in the MMI.
5.5.6. [API] The Delivered System shall identify the location of the occurrence accurately and include this information in the alarm details.

d. ++**Machine learning pipeline**++

5.6. [Pipeline] ++**Data pre-processing and model training**++ environment
5.6.1. [Pipeline] The ++**machine learning pipeline**++ shall be able to be performed in Python language on both ++**local workstation**++ and ++**AWS SageMaker**++.
5.6.2. [ML] ++**Feature engineering**++ shall be performed include but not limited to ++**image padding**++ and ++**image augmentation**++ to facilitate model training.
5.6.3. [ML] Different machine learning or deep learning algorithms shall be developed in OACS ++**machine learning module**++ including but not limited to ++**image classification algorithm**++, ++**semantic segmentation algorithm**++ or ++**object detection algorithm**++ to minimize the fault alarm rate from OPMS.

#### [3.4.1]–[3.4.5] Optional items

3.4 Options

The overhead line alarm classification system and dashboard for TML and TCL will be implemented as a pilot scheme. The OACS setup should be able to be converted for use on other existing lines as an optional item.

This option will not be included in the initial cost. Only the costs related to design adjustments, delivery, testing, and commissioning for other lines will be charged under the optional item.

The followings are the Options to Contract which may be exercised by the Employer any time prior to the latest date for exercising of each Option stated in the Form of Tender:

1. [ML] 3.4.1 Option 1 – Expand the provision of the Delivered System to the following line with Machine learning service: Light Rail Line.
2. [ML] 3.4.2 Option 2 – Expand the provision of the Delivered System to the following line with Machine learning service: Kwun Tong Line.
3. [ML] 3.4.3 Option 3 – Provision of the Delivered System in addition to the migration of MTR existing OACS of the following line with Machine learning service: East Rail Line.
4. [ML] 3.4.4 Option 4 – Provision of a machine learning model integrated with the platform which can count the number of masts appeared before and after the electric arc occurrence in the video footage.
5. [Approach] 3.4.5 In the event of Option 1 / Option 2 / Option 3 / Option 4 exercised by the Employer, the Contractor shall conduct the design, delivery, test and commissioning.

#### [4.1.8]

4.1.8 The Contractor shall ensure that development of the Delivered System shall be modular based design allowing for future line expansion and development with minimal changes, to achieve the false alarm rate reduction. It is an integrated system consisting of the following sub-systems, namely:

1. [API] Web-based MMI:
1.1. [API] Verification module
1.2. [API] Dashboard module
1.3. [API] Admin module
1.4. [ML] ++**Machine learning module**++
2. [API] Backend system
2.1. [API] Web server (i.e. host of web-based MMI)
2.2. [API] Application server
2.2.1. [API] Security module
2.2.2. [API] Data import and export module
2.2.3. [API] Dashboard and analytics backend module
2.2.4. [API] Database & network configuration management module
2.2.5. [API] API module
2.3. [API] Database server
3. [Pipeline] ++**Machine learning pipeline**++

#### [4.2.1]

4.2.1 The Contractor shall design, develop, and deliver a user-friendly web-based OACS MMI to support the below operation functions:

1. [API] Verification module
1.1. [API] Query alarm information.
1.2. [API] View and edit (e.g. add tagging) an alarm information view.
1.3. [ML] Label the alarm records manually.
2. [API] Dashboard module
2.1. [API] View and interact with reports, charts, dashboard, and the statistical analysis conducted by the Delivered System with the predefined combination of the fields in concerned datasets of the OACS with filtering and sorting functions available to the user.
2.2. [Approach] View and interact with resources within dashboard module with statistical inference conducted by the Delivered System to minimize the false alarm numbers.
2.3. [ML] Review the label effort by tracking the maintenance ground truth activity by user in a separate page, and can be filtered based on daily/monthly, fault section, mainline, up/down/all track criteria.
2.4. [ML] Quick review on prospective of predicted/ ground truth data in monthly / weekly format.
2.5. [ML] Take model accuracy chart as reference, in compare ground truth result of correct/wrong spark to evaluate necessary of process retrain on ML model.
2.6. [ML] Consider the necessity of retraining the ML model by clearly display the number of fault in the chart.
2.7. [ML] Forecast whether the model's performance will improve or decline in the future by visualizing the percentage change of the verified ground truth.
2.8. [API] Monitor operator performance via activity chart, which evaluates the frequency of labelling work performed by different operators.
2.9. [API] Export reports and graphs.
2.10. [API] Compare results of before and after site adjustments by flexible dashboard filters.
3. [API] Admin module
3.1. [API] User management module
3.1.1. [API] Create a user
3.1.2. [API] Modify a user
3.1.3. [API] Delete a user
3.1.4. [API] User Login
3.1.5. [API] User Logout
3.2. [API] Role management module
3.2.1. [API] Create a role
3.2.2. [API] Modify a role
3.2.3. [API] Delete a role
3.3. [API] Data management module
3.3.1. [API] Import and export an alarm information (e.g. manual labelled records and inference labelled records) and associated information (e.g. image)
4. [ML] Machine learning module
4.1. [Pipeline] Model training – New Training module
4.1.1. [Pipeline] Train a new model with the input data configuration
4.2. [Pipeline] Model training - Training result module
4.2.1. [Pipeline] Train a new model
4.2.2. [API] Review the trained model performance in concerned datasets of the OACS with filtering and sorting functions available to the user, including but not limited to:
4.2.2.1. [API] Training id/ Name
4.2.2.2. [API] Trained model storage
4.2.2.3. [API] Training job creation time
4.2.2.4. [API] Training job duration
4.2.2.5. [API] Training job status
4.2.2.6. [API] Deployment status
4.2.3. [Pipeline] Deploy the selected model
4.2.4. [ML] Build the reports, charts, and dashboard, and conduct the statistical analysis by the predefined combination of the fields in concerned datasets of the OACS machine learning training result with filtering and sorting functions available to the user, including but not limited to:
4.2.4.1. [ML] F1 curve
4.2.4.2. [ML] Confusion Matrix
4.3. [Pipeline] Inference Admin - New inference job module
4.3.1. [ML] Label the selected alarm records with one-click functionality by the machine learning model inference functionality
4.3.2. [ML] Label the selected alarm records with the machine learning model inference functionality
4.4. [Pipeline] Inference Admin – Inference result module
4.4.1. [API] Query and view the historical inference record in concerned datasets of the OACS with filtering and sorting functions available to the user, including but not limited to:
4.4.1.1. [API] Inference job id/ Name
4.4.1.2. [API] Inference job creation time
4.4.1.3. [API] Inference job duration
4.4.1.4. [API] Inference job status
4.4.1.5. [API] Inference job alarm records
4.4.1.6. [ML] Inference job output

#### [4.2.2]

1. [ML] 4.2.2 The web user interface of OACS shall allow the user to visualise the performance of the machine learning model.

#### [4.2.3]

1. [API] 4.2.3 The suggested web-based OACS MMI refer to the Appendix C.

#### [4.3.1]

1. [API] The provision of the secure communication between the client and the application server. The methodology and technical protocol used shall be proposed by the Contractor and approved by the Engineer.

#### [4.3.2]

1. [API] The provision of the secure communication between the web server and the database server. The methodology and technical protocol used shall be proposed by the Contractor and approved by the Engineer.
2. [API] Security module
2.1. [API] Manage user identity, user credential and authorization rights (e.g. Create, delete, update)
2.2. [API] Authenticate access to different applications and systems.
3. [Pipeline] Data import and export module
3.1. [API] Allow the user to import and export the desired data in common file formats.
3.2. [Pipeline] The Contractor shall design and develop an automatic script to export the data and the video files from the data source.
3.3. [Pipeline] The Contractor shall be responsible for the data connection for existing data source from extraction from on-premise operation console to the MTR cloud data lake in AWS S3.
4. [Approach] Dashboard and analytics backend module
4.1. [API] Allow the user to build the reports, chart and dashboard and conduct the statistical analysis by defining the predefined combination of the fields in concerned datasets of the OACS with filtering and sorting functions available to the user. The methodology shall be proposed by the Contractor and approved by the Engineer.
4.2. [Approach] Allow the user to conduct the statistical inference to suggest the probability of the false alarm rate to minimize the false alarm rate. The methodology shall be proposed by the Contractor and approved by the Engineer.
5. [API] Database & network configuration management module
5.1. [API] System configuration (e.g. database configuration, proxy setting, route setting)
5.2. [API] Parameters setting (e.g. global variable, layout, color)
6. [API] API module for OACS
7. [API] The provision of API data shall be the predefined combination of the fields in concerned datasets of the OACS available to the user. The methodology shall be proposed by the Contractor and approved by the Engineer.
8. [API] The API shall support retrieving, creating, updating, and deleting the data to multiple interfaces concurrently through a standard protocol (POST, PUT, PATCH, DELETE, GET) approved by the Employer’s Engineer.
9. [API] The Contractor shall ensure that the frequent API call is prohibited in the Platform to protect from any kind of attack.

#### [4.4]

4.4 ++**Machine learning model**++

1. [ML] 4.4.1 The Contractor shall design, develop, and deliver the optimized CNN-based or other architectures with efficient hyperparameter setting to minimize the false alarm rate, which shall be evaluated by the designed metrics, unless otherwise approved by the Engineer.

4.4.2 The computer vision algorithms or machine learning techniques shall include but not be limited to:

2.1. [ML] Convolution Neural Network (CNN)
2.2. [ML] Object Detection Algorithm
2.3. [ML] Single or multiple-step models
2.4. [ML] Model stacking

3. [ML] 4.4.3 The Contractor shall evaluate the quality of the model predictions by splitting training data into a training set, testing set and validating set. The performance of the model shall meet the performance requirement as stated in Section 5 in this Specification.

#### [4.5]

4.5 ++**Machine learning pipeline**++

4.5.1 Alarm Summary

1. [API] The OACS shall include summary dashboards to monitor the number and trend of defect alarms.

4.5.2 Workflow Notification

2. [API] The OACS shall be able to send out a notification to the user to follow up if alarms are detected.
3. [API] The OACS shall be able to send out a reminder to the user for any outstanding alarm that has not been verified.
4. [API] The OACS shall be able to send out notification to the user with a data flow chart attached.

4.5.3 ++**Training Environment**++

5. [Pipeline] The ++**machine learning pipeline**++ shall be able to be performed on both ++**local workstations**++ and ++**AWS SageMaker**++.
6. [Pipeline] The environment shall support ++**Python SDK**++ integration.
7. [Pipeline] The environment shall support integration with notebooks.
8. [Pipeline] The environment shall provide tracking of the history of data within the pipeline execution.
9. [Pipeline] The environment shall support caching designated steps in the pipeline.

4.5.4 ++**Processing Job**++

10. [Pipeline] The pipeline shall support data processing workloads, such as ++**feature engineering**++, data validation, model evaluation and model interpretation in a container.
11. [Pipeline] The pipeline shall support customised container images.
12. [Pipeline] The pipeline shall provide prebuilt Docker images which include ++**Apache Spark**++ and other dependencies needed to run distributed data processing jobs.

4.5.5 ++**Training Job**++

13. [Pipeline] The ++**training environment**++ shall be ++**dockerised**++ with computer vision-based algorithms built such as ++**image classification algorithm**++, ++**semantic segmentation algorithm**++ or ++**object detection algorithm**++ for image processing.

4.5.6 ++**Model Registry**++

14. [Pipeline] The pipeline shall support model versions management and managing the models’ approval status.
15. [Pipeline] The pipeline shall support automating model deployment with ++**CICD**++.
16. [Pipeline] The pipeline shall support creating model package groups that contain different versions of a model.

4.5.7 End point

17. [Pipeline] The pipeline shall support a persistent endpoint to get one prediction at a time.
18. [Pipeline] The pipeline shall support running multiple models in the same endpoint.
19. [Pipeline] The pipeline shall support running multiple variants of a model in the same endpoint.
20. [Pipeline] The pipeline shall support running combinations of models and variants in the same endpoint.
21. [Pipeline] The pipeline shall support getting inferences on entire datasets.

4.5.8 ++**Data pre-processing and model training**++

22. [Pipeline] The Contractor shall pre-process the video to ensure the image dataset could be available before the labelling.
23. [ML] The Contractor shall perform appropriate ++**feature engineering**++, including but not limited to ++**image padding**++ and ++**image augmentation**++ to facilitate model training.
24. [ML] The Contractor shall use computer vision-based algorithms such as ++**image classification algorithm**++, ++**semantic segmentation algorithm**++ or ++**object detection algorithm**++ for developing the ++**machine learning models**++ to minimise the fault alarm received from OPMS.
25. [Pipeline] The OACS shall provide an automatic routine update to retrain the model with the verified record labelled from the user.

4.5.9 ++**Model Inferencing**++

26. [Pipeline] The OACS shall support daily ingestion of full day traffic hour data with data cut-off no earlier than 1AM next day and no less than 800 High-Definition video clips of 5 second duration.
27. [Pipeline] The OACS shall support daily inference of full day traffic hour data and complete with result available no later than noon next day.

4.5.10 ++**Model Monitoring**++

28. [ML] The OACS shall continuously monitor the quality of ++**machine learning models**++ in production for a single model endpoint.
29. [ML] The OACS shall support ++**data quality monitoring**++.
30. [ML] The OACS shall support ++**model quality metrics**++, such as ++**accuracy monitoring**++.
31. [ML] The OACS shall support ++**bias drift monitoring**++.
32. [ML] The OACS shall support ++**feature attribution drift monitoring**++.
33. [Pipeline] The OACS shall support scheduled job monitoring.
34. [API] The OACS shall support the reports, charts, and dashboard from all data science modelling result in the web-based MMI.

4.5.11 Interfacing with external API endpoint

35. [API] The OPMS alarm data will be shared with external stakeholders for research purposes. In addition, external stakeholders will develop and host their ++**machine learning endpoint**++.
36. [API] ++**The Contractor shall provide data connection and API interface for inferencing the alarm result by an external endpoint.**++
37. [API] The OACS shall be able to incorporate the ++**inferencing result by an external endpoint**++ in the Web User Interface.

#### [5.4.1]

5.4 ++**Machine learning operations (MLOps)**++

1. [Approach] 5.4.1 The Contractor shall design and develop the OACS by adopting machine learning operations (++**MLOps**++) approach.

2. [Pipeline] The historical status of all data science model and all data science training information can be tracked and centralized during the ++**machine learning operations**++, including but not limited to:
2.1. [ML] Manually labelled alarm records
2.2. [ML] Labelled alarm records by machine learning mode inference

3. [Pipeline] The ++**machine learning pipeline**++ shall be ++**automated and monitored**++.

4. [Pipeline] ++**Continuous training**++ shall be enabled to retrain the ML model with the verified record from the user.

#### [5.5]

5.5 ++**Machine learning model**++ training and evaluation

1. [ML] 5.5.1 The Contractor submit the general performance data unless otherwise approved by the Engineer.

2. [ML] True Positive (TP), False Positive (FP), False Negative (FN) and True Negative (TN) of the alarm are defined as below:

Predicted

Image with Electric Arc           Overhead Line image

Image with          TP (True Positive)                FN (False Negative)
Electric Arc

Overhead             FP (False Positive)               TN (True Negative)
Line image

3. [ML] 5.5.3 The performance of ++**machine learning model**++ shall be evaluated by the ++**F1 score**++ to ensure the false alarm rate could be minimized. The ++**machine learning model**++ shall achieve ++**F1 score**++ > 0.80 for all lines included in the OACS or at least better than existing models in EAL for classes in common (i.e. normal spark, spark, yellow flame and excessive spark), unless otherwise approved by the Engineer. Below are the performance metrics for EAL:

4. [ML] 5.5.4 The Delivered System should capture all important information in source video and eliminate inconsistent conclusion drawn from sampled images with image’s source video clip, include but not limited to loss of information caused by inadequate frame sampling frequency (low fps image capture).

5. [ML] 5.5.5 The Delivered System should consider overhead line equipment when determining the type of spark refer to Appendix D, and shall implement a rule-based approach to mark the name of the overhead line equipment according to a mapping table uploaded by the user, the landmark session and the detection result for overhead lines equipment.

6. [ML] 5.5.6 The Contractor shall submit the ++**Model Verification Record**++ of the verification for the ++**machine learning model**++ for deployment with 95% accuracy achieved (i.e., ++**F1 score**++ > 0.95) with at least 2000 randomly selected processed alarm for each line, unless otherwise approved by the Engineer, each with the following:

6.1. [ML] Model prediction result with all samples’ fault ID
6.2. [ML] Actual observation from the source video clip with all samples’ fault ID
6.3. [ML] Actual observation from the source used for model prediction, e.g., images, with all samples’ fault ID

#### [5.8]

5.8 Cloud-Agnostic Design

1. [Approach] 5.8.1 The application must be a cloud-agnostic software application to ensure deployment across multiple cloud platforms (e.g., AWS, Azure, Alibaba) and on-premises environments without vendor lock-in.
2. [Pipeline] 5.8.2 The application must be designed to enable easy migration between cloud and on-premises environments (i.e. use of container).
3. [Approach] 5.8.3 The application must avoid dependency on proprietary vendor specific resources, services, databases, and APIs.
4. [Pipeline] 5.8.4 The application should utilize ++**containerization**++ and include all necessary dependencies to ensure functionality on any supported platform to ensure consistent runtime behavior across different cloud and on-premises environments.
5. [Pipeline] 5.8.5 Upon confirmation from the Engineer, the contractor shall migrate the application to on-premises server provided. The technical specifications of the server can be found in Appendix I.
"""

REQ = Path(__file__).resolve().parent.parent.parent / 'system-architecture.md'

if __name__ == '__main__':
    text = REQ.read_text()
    head, _, _ = text.partition('## Appendix B. Contract requirements\n')
    REQ.write_text(head + HEADER + BODY.lstrip() + '\n')
    print('written', len(HEADER + BODY))