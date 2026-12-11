# Machine learning pipeline

**Owner:** Nafis Ul Islam  
**System:** Overhead Line Alarm Classification System (OACS), Tuen Ma Line and Tung Chung Line

The model accuracy target is an F1 score greater than 0.95.

Run the pipeline on local workstations, and on premises before production.

The picture examples are in three appendices:

- Appendix B holds two OPMS alarm images. Both are labelled "Excessive electric arc" (燃弧时长). One is a true alarm because the arc is visible. The other is a false alarm because no arc is visible.
- Appendix D holds the spark-type rule and the overhead-line equipment pictures. East Rail classifies a spark by size only: a normal spark is a small spark that does not cover the overhead line. This system classifies by spark size and by whether other overhead-line equipment is in the picture. A normal spark includes a small spark that does not cover the overhead line, and a normal-sized spark near overhead-line equipment.
- Appendix H holds one example image for each false-positive case: tunnel paint / label, ceiling grid, black, lighting, star, cloud, sky, and building.

## Alarm summary

Include summary dashboards that monitor the number and trend of defect alarms.

The dashboard layout is Appendix C, Figure 3. The alarm images those counts come from are the true-alarm and false-alarm pair in Appendix B.

## Workflow notification

- Send a notification to the user to follow up when alarms are detected.
- Send a reminder to the user for any outstanding alarm that has not been verified.
- Send a notification to the user with a data-flow chart attached.

No appendix contains the notification text or a sample data-flow chart. The alarm a notification refers to is the true or false excessive-electric-arc example in Appendix B.

## Training environment

- Run the machine learning pipeline on local workstations.
- Support Python SDK integration.
- Support integration with notebooks.
- Track the history of data within each pipeline execution.
- Support caching of designated steps in the pipeline.

No appendix describes the workstation, the Python SDK, or the notebook setup. The images a training run uses are in Appendix B, Appendix D, and Appendix H.

## Processing job

- Support data-processing workloads in a container, including feature engineering, data validation, model evaluation, and model interpretation.
- Support custom container images.
- Provide prebuilt Docker images that include Apache Spark and the other dependencies needed to run distributed data-processing jobs.

No appendix describes the container images or the processing jobs. The images those jobs process are in Appendix B, Appendix D, and Appendix H.

## Training job

Dockerise the training environment. Include computer-vision algorithms for image processing, such as image classification, semantic segmentation, or object detection.

No appendix describes the training container. The pictures to train on are in Appendix B, Appendix D, and Appendix H. The spark-size and equipment rule to train against is the text at the top of Appendix D.

## Model registry

- Manage model versions and each model's approval status.
- Automate model deployment with continuous integration and continuous deployment.
- Create model package groups that contain different versions of a model.

No appendix lists model versions or approval states. The screen that shows a training id, where the model is stored, job status, and deployment status is Appendix C, Figure 4b.

## Endpoint

- Provide a persistent endpoint that returns one prediction at a time.
- Run multiple models in the same endpoint.
- Run multiple variants of a model in the same endpoint.
- Run combinations of models and variants in the same endpoint.
- Run inference on an entire dataset.

No appendix specifies the endpoint address or a sample response. The screens for running inference and reading the result are Appendix C, Figures 5a, 5b, 5c, and 5d.

## Data pre-processing and model training

- Pre-process the video so the image dataset is available before labelling.
- Perform feature engineering for training, including image padding and image augmentation.
- Develop the models with computer-vision algorithms, such as image classification, semantic segmentation, or object detection, to minimise the false alarms received from the Overhead Line Pantograph Monitoring system (OPMS).
- Provide an automatic routine that retrains the model with the verified records labelled by the user.

Use these appendices as the labelled examples:

- Appendix B for a true arc against a false arc on the same OPMS alarm type.
- Appendix D for spark size, a normal spark beside equipment, and the equipment pictures.
- Appendix H for the eight false-positive patterns.

No appendix contains the video files, the padding settings, or the augmentation settings.

## Model inferencing

- Ingest a full day of traffic-hour data. The cut-off is no earlier than 01:00 the next day, and a day contains no fewer than 800 high-definition video clips of 5 seconds each.
- Run inference on that full day of traffic-hour data, with results available no later than 12:00 the next day.

No appendix contains the daily traffic-hour clips. A single alarm of the kind those clips contain is shown in Appendix B. The inference screens are Appendix C, Figures 5a to 5d.

## Model monitoring

- Continuously monitor the quality of the machine learning models in production for a single model endpoint.
- Monitor data quality.
- Monitor model quality, including accuracy.
- Monitor bias drift.
- Monitor feature-attribution drift.
- Monitor scheduled jobs.
- Provide the reports, charts, and dashboard for all data-science modelling results in the web MMI.

The chart layouts are in Appendix C:

- Figure 3 for the dashboard.
- Figure 4b for the F1 curve.
- Figure 4c for the confusion matrix.

No appendix contains sample drift numbers or a sample monitoring log. The pictures behind a false alarm on that dashboard are in Appendix B and Appendix H.

## External model endpoint

OPMS alarm data will be shared with external stakeholders for research. Those stakeholders will develop and host their own machine learning endpoint.

- Provide the data connection and the API so an external endpoint can infer an alarm result.
- Show that external inference result in the web MMI.

Appendix G does not contain alarm records. It names the interface standard to follow: Operation Engineering Standard S/CC-tel/DS/19(99), "Design Guide for Data Interface with Data Studio". The screen that shows an inference result on an alarm is Appendix C, Figure 5c and Figure 5d. The alarm image itself is Appendix B.

## Machine learning operations

Design and run OACS with a machine learning operations approach.

- Track and centralise the historical status of every data-science model and every training run. Include manually labelled alarm records and alarm records labelled by model inference.
- Automate the machine learning pipeline and monitor it.
- Enable continuous training so the model retrains on the verified records labelled by the user.

The training-result screen that holds that history is Appendix C, Figure 4a and Figure 4b. The records being labelled are the images in Appendix B, Appendix D, and Appendix H. No appendix contains a sample label file or a sample training log.

## Model training and evaluation

Submit the general performance data unless the Engineer approves otherwise.

Define each alarm result as follows.

|  | Predicted: image with electric arc | Predicted: overhead line image |
|---|---|---|
| Actual: image with electric arc | True positive | False negative |
| Actual: overhead line image | False positive | True negative |

The picture pair for that table is Appendix B: the visible arc is the true alarm, and the clip with no visible arc is the false alarm. Both were raised by OPMS as excessive electric arc.

Evaluate the model by the F1 score so the false-alarm rate is minimised. Aim for an F1 score greater than 0.95. The classes in common with the existing East Rail Line model are normal spark, spark, excessive spark, and yellow flame. How those classes differ from East Rail is written at the top of Appendix D. The F1 curve and the confusion matrix are drawn as Appendix C, Figure 4b and Figure 4c. No appendix prints the East Rail numeric scores.

Score the source video. Do not draw a conclusion from sampled stills that disagrees with the clip those stills came from. That includes loss of information from a frame rate that is too low. The stills in Appendix B, Appendix D, and Appendix H are examples only. The decision has to agree with the video those stills came from.

When deciding the spark type, take the overhead line equipment into account. The rule and the equipment pictures are in Appendix D. Mark the equipment name with a rule that uses the mapping table uploaded by the user, the landmark, and the detection result for the overhead line equipment. Appendix D does not include the mapping table. The user uploads that table.

For deployment, prepare a model verification record that shows an F1 score greater than 0.95 on at least 2,000 randomly selected processed alarms for each line, unless the Engineer approves otherwise. For every sample include:

- The model prediction, with the fault ID.
- What was observed in the source video, with the fault ID.
- What was observed in the input used for the prediction, such as the images, with the fault ID.

No appendix contains those 2,000 alarms. Build the record in the same shape as Appendix B: one OPMS alarm, one image, and a true or false decision.

## Network

- The web MMI must be reachable from the MTR corporate network, including Data Studio and MTR offices.
- Encrypt data in transit between networks with SSL/TLS.

Appendix F does not contain network diagrams or sample traffic. It names the standard to follow: Operation Engineering Standard S/CC-tel/DS/16(99), "Design Standard – Network Security for Operating Railway Data Networks and Systems".

## Security

- Secure all traffic between the web MMI and the backend system on the private network.
- Place a web application firewall in front of the web server.
- The firewall must protect the web application with user-configurable rules that allow, block, or monitor web requests based on predefined conditions.
- Those conditions include IP addresses, HTTP headers, HTTP body, URL strings, SQL injection, and cross-site scripting, unless the Engineer agrees otherwise.

The same standard named in Appendix F covers this. No appendix lists the firewall rules or sample blocked requests.

## Deployment

- Keep the application free of lock-in to one vendor's resources, services, databases, and APIs, so it can run on premises.
- Use containers, and include the dependencies the application needs, so behaviour stays the same across the environments it runs on.
- When the Engineer confirms it, move the application to the on-premises server that is provided.

Appendix I is the hardware specification. The specification points to a separate document for that server. The server table is not printed in Appendix I itself.
